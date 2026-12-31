import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { mockApi, renderApp } from "./helpers";

// D-70 on a build (D-73): an external build's contents suggested from its tag, each ticked.

beforeEach(() => sessionStorage.clear());

const META = { revision: 2, created_by: "u", created_at: "", updated_by: "u", updated_at: "" };
const product = (p: Record<string, unknown>) => ({
  purpose: "x",
  package_type: "software",
  lifecycle_source: null,
  release_source: null,
  extended_support_purchased: false,
  old_lines_maintained: false,
  newest_line_only: false,
  newest_line_policy_url: null,
  orchestration: false,
  operating_system: false,
  manual_lifecycle: [],
  chart_repo_url: null,
  chart_name: null,
  image_repository: null,
  image_source: "external",
  builds: [],
  candidate_product_ids: [],
  meta: META,
  ...p,
});

const POSTGRES = product({
  product_id: "postgres-image",
  display_name: "postgres",
  package_type: "image",
  image_repository: "docker.io/library/postgres",
  builds: [
    {
      tag: "15.20-trixie",
      contents: [{ product_id: "postgresql", version: "15.4", distro: false, provenance: "manual" }],
      base_build: null,
      added_software: [],
      build_stages: [],
      build_date: null,
      digest: null,
    },
  ],
});
const PRODUCTS = [
  product({ product_id: "postgresql", display_name: "PostgreSQL" }),
  product({ product_id: "debian", display_name: "Debian", operating_system: true }),
  POSTGRES,
];

const proposal = (p: Record<string, unknown>) => ({
  product_name: null,
  existing_installation_id: null,
  existing_version: null,
  lifecycle_source: "endoflife:x",
  ...p,
});

const CONTENTS = {
  repository: "docker.io/library/postgres",
  tag: "15.20-trixie",
  known: true,
  proposals: [
    proposal({
      name: "PostgreSQL", version: "15.20", distro: false, reason: "15.20 in the tag",
      product_id: "postgresql", product_name: "PostgreSQL", state: "differs",
      existing_installation_id: "c0", existing_version: "15.4",
    }),
    proposal({
      name: "Debian", version: "13", distro: true, reason: "trixie is Debian 13",
      product_id: "debian", product_name: "Debian", state: "new",
    }),
    proposal({ name: "Go", version: "1.23", distro: false, reason: "1.23 in the tag", product_id: null, state: "not_in_catalog" }),
  ],
  notes: [],
};

const PREVIEW = {
  target_type: "software_product", target_id: "postgres-image", operation: "upsert", base_revision: 2,
  diffs: [{ path: "builds", change_type: "modified", old_value: [], new_value: [] }],
  impacts: [{ code: "x", severity: "warning", message: "check", affected_ids: [] }],
};

test("ticked suggestions are added to the build with the Image tag provenance and sent on save", async () => {
  const api = mockApi({
    "GET /products": () => PRODUCTS,
    "GET /images/builds": () => [],
    "POST /images/contents": () => CONTENTS,
    "POST /changes/preview": () => PREVIEW,
  });
  renderApp("/catalog/postgres-image?tab=builds");
  const box = await screen.findByRole("group", { name: "Suggested from the tag 15.20-trixie" }, { timeout: 2000 });
  expect(api.find("POST", "/images/contents")[0].body).toMatchObject({ product_id: "postgres-image", tag: "15.20-trixie" });
  expect(within(box).getByLabelText("Provenance: Image tag")).toBeInTheDocument();
  expect(within(box).getByText("trixie is Debian 13")).toBeInTheDocument();
  expect(within(box).getByRole("link", { name: "Add Go to the catalog" })).toHaveAttribute("href", "/catalog/new?name=Go&find=1");

  // Nothing is added until ticked.
  expect(within(box).getByRole("button", { name: "Add ticked" })).toBeDisabled();
  await userEvent.click(within(box).getByLabelText("Add PostgreSQL 15.20"));
  await userEvent.click(within(box).getByLabelText("Add Debian 13 as the distro"));
  await userEvent.click(within(box).getByRole("button", { name: "Add 2 ticked" }));

  await userEvent.click(screen.getByRole("button", { name: "Save" }));
  await waitFor(() => expect(api.find("POST", "/changes/preview")).toHaveLength(1));
  const builds = (api.find("POST", "/changes/preview")[0].body as { payload: { builds: { contents: unknown[] }[] } }).payload.builds;
  expect(builds[0].contents).toEqual([
    { product_id: "postgresql", version: "15.20", distro: false, provenance: "image-tag" },
    { product_id: "debian", version: "13", distro: true, provenance: "image-tag" },
  ]);
});

// D-84: an overwritten tag's build steps, read on Refresh evidence, offered to tick; a pin; the variable field.
const BIND = product({
  product_id: "bind9-image",
  display_name: "bind9",
  package_type: "image",
  image_repository: "docker.io/internetsystemsconsortium/bind9",
  builds: [
    {
      tag: "9.18",
      contents: [{ product_id: "bind9", version: "9.18.20", distro: false, provenance: "manual" }],
      base_build: null, added_software: [], build_stages: [], build_date: null, digest: null,
    },
  ],
  version_variables: {},
});

test("a reading from the image is set with the Image build steps provenance; the variable is sent on save", async () => {
  const api = mockApi({
    "GET /products": () => [product({ product_id: "bind9", display_name: "BIND" }), BIND],
    "GET /images/builds": () => [],
    "POST /images/contents": () => ({
      repository: "docker.io/internetsystemsconsortium/bind9", tag: "9.18", known: false, proposals: [], notes: [],
      read_from_image: [
        {
          product_id: "bind9", product_name: "BIND", version: "9.18.50", variable: "BIND9_VERSION", instruction: "ARG",
          reason: "ARG BIND9_VERSION=9.18.50 in 9.18's build steps, read 2026-12-31", state: "differs",
          existing_installation_id: "c0", existing_version: "9.18.20", newer: true,
        },
      ],
      pin: { tag: "9.18.50", reason: "Docker Hub lists 9.18.50, the same image: pin it so the tag names its version." },
    }),
    "POST /changes/preview": () => ({ ...PREVIEW, target_id: "bind9-image" }),
  });
  renderApp("/catalog/bind9-image?tab=builds");
  const box = await screen.findByRole("group", { name: "Read from the image 9.18" }, { timeout: 2000 });
  expect(within(box).getByLabelText("Provenance: Image build steps")).toBeInTheDocument();
  expect(within(box).getByText("ARG BIND9_VERSION=9.18.50 in 9.18's build steps, read 2026-12-31")).toBeInTheDocument();
  expect(within(box).getByRole("button", { name: "Set ticked" })).toBeDisabled();
  await userEvent.click(within(box).getByLabelText("Set BIND 9.18.50 (BIND9_VERSION)"));
  await userEvent.click(within(box).getByRole("button", { name: "Set ticked" }));
  expect(screen.getByLabelText("Version of BIND")).toHaveValue("9.18.50");

  await userEvent.click(screen.getByText("Version variables"));
  await userEvent.type(screen.getByLabelText("Version variable of BIND"), "BIND9_VERSION");
  await userEvent.click(within(box).getByRole("button", { name: "Use 9.18.50" }));
  expect(screen.getByLabelText("Tag")).toHaveValue("9.18.50");

  await userEvent.click(screen.getByRole("button", { name: "Save" }));
  await waitFor(() => expect(api.find("POST", "/changes/preview")).toHaveLength(1));
  const payload = (api.find("POST", "/changes/preview")[0].body as { payload: { builds: { tag: string; contents: unknown[] }[]; version_variables: unknown } }).payload;
  expect(payload.builds[0]).toMatchObject({
    tag: "9.18.50",
    contents: [{ product_id: "bind9", version: "9.18.50", distro: false, provenance: "image-config" }],
  });
  expect(payload.version_variables).toEqual({ bind9: "BIND9_VERSION" });
  const sent = api.find("POST", "/images/contents").at(-1)?.body as { version_variables?: unknown };
  expect(sent.version_variables).toEqual({ bind9: "BIND9_VERSION" });
});

// D-85: the distro the tag ships, read from the official-images list, offered to tick.
const PYTHON = product({
  product_id: "python-image",
  display_name: "python",
  package_type: "image",
  image_repository: "docker.io/library/python",
  builds: [
    {
      tag: "3.12-slim",
      contents: [{ product_id: "python", version: "3.12.16", distro: false, provenance: "manual" }],
      base_build: null, added_software: [], build_stages: [], build_date: null, digest: "sha256:abc",
    },
  ],
  version_variables: {},
});
const DISTRO = {
  name: "Debian", version: "13", distro: true, reason: "From Docker's official-images list",
  product_id: "debian", product_name: "Debian", state: "new", existing_installation_id: null,
  existing_version: null, lifecycle_source: "endoflife:debian", source: "official_images",
  hover: "Debian 13 from Docker's official-images list (3.12.16-slim-trixie at sha256:abc, read 2026-12-31)",
};

test("the distro read for the tag is set as the build's distro with the Image build steps provenance", async () => {
  const api = mockApi({
    "GET /products": () => [product({ product_id: "python", display_name: "Python" }), product({ product_id: "debian", display_name: "Debian", operating_system: true }), PYTHON],
    "GET /images/builds": () => [],
    "POST /images/contents": () => ({
      repository: "docker.io/library/python", tag: "3.12-slim", known: true, proposals: [], notes: [],
      read_from_image: [], pin: null, distro: DISTRO, distro_note: null, distro_note_hover: null,
    }),
    "POST /changes/preview": () => ({ ...PREVIEW, target_id: "python-image" }),
  });
  renderApp("/catalog/python-image?tab=builds");
  const box = await screen.findByRole("group", { name: "Read from the image 3.12-slim" }, { timeout: 2000 });
  expect(api.find("POST", "/images/contents")[0].body).toMatchObject({ digest: "sha256:abc" });
  expect(within(box).getByText("From Docker's official-images list")).toBeInTheDocument();
  expect(within(box).getByRole("button", { name: "Set ticked" })).toBeDisabled();
  await userEvent.click(within(box).getByLabelText("Set Debian 13 as the distro"));
  await userEvent.click(within(box).getByRole("button", { name: "Set ticked" }));
  await userEvent.click(screen.getByRole("button", { name: "Save" }));
  await waitFor(() => expect(api.find("POST", "/changes/preview")).toHaveLength(1));
  const builds = (api.find("POST", "/changes/preview")[0].body as { payload: { builds: { contents: unknown[] }[] } }).payload.builds;
  expect(builds[0].contents).toEqual([
    { product_id: "python", version: "3.12.16", distro: false, provenance: "manual" },
    { product_id: "debian", version: "13", distro: true, provenance: "image-config" },
  ]);
});

test("a missing distro product says to add it; a marked distro that differs is a note", async () => {
  mockApi({
    "GET /products": () => [product({ product_id: "python", display_name: "Python" }), PYTHON],
    "GET /images/builds": () => [],
    "POST /images/contents": () => ({
      repository: "docker.io/library/python", tag: "3.12-slim", known: true, proposals: [], notes: [],
      read_from_image: [], pin: null,
      distro: { ...DISTRO, name: "Alpine Linux", version: "3.24", product_id: null, product_name: null, state: "not_in_catalog", source: "build_steps" },
      distro_note: null, distro_note_hover: null,
    }),
  });
  renderApp("/catalog/python-image?tab=builds");
  const box = await screen.findByRole("group", { name: "Read from the image 3.12-slim" }, { timeout: 2000 });
  expect(within(box).getByRole("link", { name: "Add Alpine Linux to the catalog as an operating system" })).toHaveAttribute(
    "href",
    "/catalog/new?name=Alpine%20Linux&find=1&os=1",
  );
  expect(within(box).queryByRole("button", { name: "Set ticked" })).not.toBeInTheDocument();
});
