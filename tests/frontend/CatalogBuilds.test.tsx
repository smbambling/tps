import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { fromDockerfile } from "@/components/catalog/builds";

import { mockApi, renderApp } from "./helpers";

// D-73: an image product's builds in the Catalog (external contents, custom base builds).

beforeEach(() => sessionStorage.clear());

const META = { revision: 3, created_by: "u", created_at: "", updated_by: "u", updated_at: "" };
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
const build = (b: Record<string, unknown>) => ({
  contents: [],
  base_build: null,
  added_software: [],
  build_stages: [],
  build_date: null,
  digest: null,
  ...b,
});

const PYTHON = product({
  product_id: "python-image",
  display_name: "Python",
  package_type: "image",
  image_repository: "docker.io/library/python",
  builds: [
    build({
      tag: "3.12.16-slim",
      contents: [{ product_id: "python", version: "3.12.16", distro: false, provenance: "image-tag" }],
    }),
  ],
});
const IRRD = product({
  product_id: "arin-irrd4",
  display_name: "arin-irrd4",
  package_type: "image",
  image_repository: "harbor.example.com/arin/arin-irrd4",
  image_source: "custom",
  builds: [
    build({
      tag: "2026.12.1",
      base_build: { product_id: "python-image", tag: "3.12.16-slim" },
      added_software: [{ product_id: "irrd", version: "4.2.9", distro: false, provenance: "manual" }],
      build_date: "2026-12-01",
    }),
  ],
});
const PRODUCTS = [
  product({ product_id: "python", display_name: "Python" }),
  product({ product_id: "debian", display_name: "Debian", operating_system: true }),
  product({ product_id: "irrd", display_name: "IRRd" }),
  PYTHON,
  IRRD,
];
const BUILDS = [
  {
    product_id: "python-image", image_name: "python", source: "external", tag: "3.12.16-slim",
    reference: "python:3.12.16-slim", build_date: null, chain_problem: null,
    contents: [
      { product_id: "python", product_name: "Python", version: "3.12.16", distro: false, origin: "added", from_build: "python:3.12.16-slim" },
      { product_id: "debian", product_name: "Debian", version: "12", distro: true, origin: "added", from_build: "python:3.12.16-slim" },
    ],
  },
  {
    product_id: "python-image", image_name: "python", source: "external", tag: "3.12.15-slim",
    reference: "python:3.12.15-slim", build_date: null, chain_problem: null, contents: [],
  },
];
const NO_TAG = { repository: null, tag: "", known: false, proposals: [], notes: [] };
const preview = (impacts: unknown[] = []) => ({
  target_type: "software_product", target_id: "x", operation: "upsert", base_revision: 3,
  diffs: [{ path: "builds", change_type: "modified", old_value: [], new_value: [] }],
  impacts,
});

test("an external build's contents: suggested from the tag, the distro marked, sent on save", async () => {
  const api = mockApi({
    "GET /products": () => PRODUCTS,
    "GET /images/builds": () => BUILDS,
    "POST /images/contents": () => ({
      repository: "docker.io/library/python", tag: "3.12.16-slim", known: true, notes: [],
      proposals: [{
        name: "Python", version: "3.12.16", distro: false, reason: "3.12.16 in the tag", product_id: "python",
        product_name: "Python", state: "inside", existing_installation_id: "c0", existing_version: "3.12.16",
        lifecycle_source: "endoflife:python",
      }],
    }),
    "POST /changes/preview": () => preview([{ code: "w", severity: "warning", message: "check", affected_ids: [] }]),
  });
  renderApp("/catalog/python-image?tab=builds");
  const group = await screen.findByRole("group", { name: "Build python:3.12.16-slim" });
  expect(await within(group).findByRole("group", { name: "Suggested from the tag 3.12.16-slim" }, { timeout: 2000 })).toBeInTheDocument();
  expect(within(group).getByText("Already inside")).toBeInTheDocument();
  expect(within(group).getAllByLabelText("Provenance: Image tag")).toHaveLength(2); // the box and the row
  // No base build or added software on an external image.
  expect(within(group).queryByLabelText("Base build")).toBeNull();

  await userEvent.click(within(group).getByRole("button", { name: "Add content" }));
  const rows = within(within(group).getByRole("table", { name: "Contents of python:3.12.16-slim" })).getAllByRole("row");
  await userEvent.selectOptions(within(rows[2]).getByLabelText("Product"), "debian");
  await userEvent.type(within(rows[2]).getByLabelText("Version of Debian"), "12");
  await userEvent.click(within(rows[2]).getByLabelText("Debian is the distro"));

  await userEvent.click(screen.getByRole("button", { name: "Save" }));
  await waitFor(() => expect(api.find("POST", "/changes/preview")).toHaveLength(1));
  const body = api.find("POST", "/changes/preview")[0].body as { target_type: string; payload: { builds: unknown[] } };
  expect(body.target_type).toBe("software_product");
  expect(body.payload.builds).toEqual([
    build({
      tag: "3.12.16-slim",
      contents: [
        { product_id: "python", version: "3.12.16", distro: false, provenance: "image-tag" },
        { product_id: "debian", version: "12", distro: true, provenance: "manual" },
      ],
    }),
  ]);
});

test("a custom build: base build picker, the base's contents, added software, build stages", async () => {
  const api = mockApi({
    "GET /products": () => PRODUCTS,
    "GET /images/builds": () => BUILDS,
    "POST /changes/preview": () => preview(),
    "POST /changes/save": () => ({ target_type: "software_product", target_id: "arin-irrd4", operation: "upsert", revision: 4, preview: preview() }),
  });
  renderApp("/catalog/arin-irrd4?tab=builds");
  const group = await screen.findByRole("group", { name: "Build arin-irrd4:2026.12.1" });
  expect(within(group).getByLabelText("Build date")).toHaveValue("2026-12-01");
  const base = within(group).getByLabelText("Base build");
  await waitFor(() => expect(base).toHaveValue("python-image|3.12.16-slim"));
  const from = within(group).getByRole("group", { name: "From the base 3.12.16-slim" });
  expect(within(from).getByText("Debian")).toBeInTheDocument();
  expect(within(from).getAllByText("from python:3.12.16-slim")).toHaveLength(2);
  expect(within(group).getByLabelText("Version of IRRd")).toHaveValue("4.2.9");
  // No distro column on added software: the distro comes from the base.
  expect(within(group).queryByLabelText("IRRd is the distro")).toBeNull();

  await userEvent.selectOptions(base, "python-image|3.12.15-slim");
  expect(within(group).getByText(/records no contents yet/)).toBeInTheDocument();
  await userEvent.click(within(group).getByRole("button", { name: "Add build stage" }));
  await userEvent.type(within(group).getByLabelText("Stage name"), "builder");

  await userEvent.click(screen.getByRole("button", { name: "Add build" }));
  expect(screen.getByRole("group", { name: "Build arin-irrd4" })).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Remove build arin-irrd4" }));

  await userEvent.click(screen.getByRole("button", { name: "Save" }));
  await waitFor(() => expect(api.find("POST", "/changes/save")).toHaveLength(1));
  const body = api.find("POST", "/changes/save")[0].body as { base_revision: number; payload: { builds: Record<string, unknown>[] } };
  expect(body.base_revision).toBe(3);
  expect(body.payload.builds).toEqual([
    build({
      tag: "2026.12.1",
      base_build: { product_id: "python-image", tag: "3.12.15-slim" },
      added_software: [{ product_id: "irrd", version: "4.2.9", distro: false, provenance: "manual" }],
      build_stages: [{ build: { product_id: "python-image", tag: "3.12.16-slim" }, stage_name: "builder" }],
      build_date: "2026-12-01",
    }),
  ]);
});

test("the source and the Builds tab on Details, and a 409 on save", async () => {
  mockApi({
    "GET /products": () => PRODUCTS,
    "GET /images/builds": () => BUILDS,
    "POST /images/contents": () => NO_TAG,
    "POST /changes/preview": () => preview(),
    "POST /changes/save": () => ({ status: 409, body: { detail: { message: "stale", current_revision: 4 } } }),
  });
  renderApp("/catalog/python-image");
  const source = await screen.findByRole("group", { name: "Source" });
  expect(within(source).getByRole("radio", { name: "External" })).toBeChecked();
  expect(screen.getByRole("tab", { name: /Builds/ })).toBeInTheDocument();
  expect(screen.queryByRole("tab", { name: /Sources/ })).toBeNull();
  await userEvent.click(within(source).getByRole("radio", { name: "Custom" }));
  expect(within(source).getByText(/TPS never asks a registry/)).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Save" }));
  expect(await screen.findByText(/This record changed\. Reload it\./)).toBeInTheDocument();
});

test("an empty image's Builds tab, and the Dockerfile's FROM lines", () => {
  // Pure: the final FROM line gives the base build, the others build stages.
  const out = fromDockerfile(
    { tag: "1", contents: [], base_build: null, added_software: [], build_stages: [], build_date: null, digest: null },
    [
      { stage_index: 0, role: "build", product_id: "golang-image", tag: "1.23-alpine3.20", stage_name: "builder", existing_installation_id: null },
      { stage_index: 1, role: "final", product_id: "python-image", tag: "3.12.16-slim", stage_name: null, existing_installation_id: null },
    ] as never,
  );
  expect(out).toEqual({
    base_build: { product_id: "python-image", tag: "3.12.16-slim" },
    build_stages: [{ build: { product_id: "golang-image", tag: "1.23-alpine3.20" }, stage_name: "builder" }],
  });
});

test("an image with no build says what to add", async () => {
  mockApi({
    "GET /products": () => [...PRODUCTS, product({ product_id: "empty", display_name: "empty", package_type: "image", image_repository: "x/empty", image_source: "custom" })],
    "GET /images/builds": () => BUILDS,
  });
  renderApp("/catalog/empty?tab=builds");
  expect(await screen.findByText("No build yet. Add the tag your team runs.")).toBeInTheDocument();
});
