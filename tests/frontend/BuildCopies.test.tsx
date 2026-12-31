import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import type { EvaluatedBaseImage } from "@/api/types";
import { ImageTagCell } from "@/components/report/BaseImageName";
import { TooltipProvider } from "@/components/ui/tooltip";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

import { ASSESSMENT, mockApi, renderApp } from "./helpers";

// D-86 (M74): an overwritten tag recorded as copies by digest; Read from image on a new build.

beforeEach(() => sessionStorage.clear());

const META = {
  revision: 2,
  created_by: "u",
  created_at: "",
  updated_by: "u",
  updated_at: "",
};
const OLD = `sha256:aaa1${"0".repeat(60)}`;
const NEW = `sha256:bbb2${"0".repeat(60)}`;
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
  version_variables: {},
  meta: META,
  ...p,
});
const build = (digest: string | null, contents: unknown[] = []) => ({
  tag: "9.18",
  contents,
  base_build: null,
  added_software: [],
  build_stages: [],
  build_date: null,
  digest,
});
const BIND = product({ product_id: "bind9", display_name: "BIND" });
const IMAGE = product({
  product_id: "bind9-image",
  display_name: "bind9",
  package_type: "image",
  image_repository: "docker.io/internetsystemsconsortium/bind9",
  builds: [build(null)],
});
const EMPTY = {
  repository: "docker.io/internetsystemsconsortium/bind9",
  tag: "9.18",
  known: false,
  proposals: [],
  notes: [],
  read_from_image: [],
  pin: null,
  distro: null,
  distro_note: null,
  distro_note_hover: null,
};
const PREVIEW = {
  target_type: "software_product",
  target_id: "bind9-image",
  operation: "upsert",
  base_revision: 2,
  diffs: [
    { path: "builds", change_type: "modified", old_value: [], new_value: [] },
  ],
  impacts: [
    { code: "x", severity: "warning", message: "check", affected_ids: [] },
  ],
};

test("Read from image fills an empty build's contents to add and records the digest read", async () => {
  const api = mockApi({
    "GET /products": () => [BIND, IMAGE],
    "GET /images/builds": () => [],
    "POST /images/contents": () => EMPTY,
    "POST /images/read": () => ({
      ...EMPTY,
      read_from_image: [
        {
          product_id: "bind9",
          product_name: "BIND",
          version: "9.18.50",
          variable: "BIND9_VERSION",
          instruction: "ARG",
          reason:
            "ARG BIND9_VERSION=9.18.50 in 9.18's build steps, read 2026-12-31",
          state: "new",
          existing_installation_id: null,
          existing_version: null,
          newer: false,
        },
      ],
      image_read: {
        digest: NEW,
        provider_name: "Docker Hub",
        read_at: "2026-12-31T12:00:00Z",
        message: null,
      },
    }),
    "POST /changes/preview": () => PREVIEW,
  });
  renderApp("/catalog/bind9-image?tab=builds");
  const read = await screen.findByRole(
    "button",
    { name: "Read from image" },
    { timeout: 2000 },
  );
  await userEvent.click(read);
  await waitFor(() => expect(api.find("POST", "/images/read")).toHaveLength(1));
  expect(api.find("POST", "/images/read")[0].body).toMatchObject({
    product_id: "bind9-image",
    repository: "docker.io/internetsystemsconsortium/bind9",
    tag: "9.18",
  });
  expect(
    await screen.findByText(/Read 9.18 from Docker Hub: digest/),
  ).toBeInTheDocument();
  const box = screen.getByRole("group", { name: "Read from the image 9.18" });
  expect(
    within(box).getByText("Not inside yet; ticking adds it"),
  ).toBeInTheDocument();
  await userEvent.click(
    within(box).getByLabelText("Add BIND 9.18.50 (BIND9_VERSION)"),
  );
  await userEvent.click(
    within(box).getByRole("button", { name: "Set ticked" }),
  );
  expect(screen.getByLabelText("Version of BIND")).toHaveValue("9.18.50");

  await userEvent.click(screen.getByRole("button", { name: "Save" }));
  await waitFor(() =>
    expect(api.find("POST", "/changes/preview")).toHaveLength(1),
  );
  const payload = (
    api.find("POST", "/changes/preview")[0].body as {
      payload: { builds: unknown[] };
    }
  ).payload;
  expect(payload.builds[0]).toMatchObject({
    tag: "9.18",
    digest: NEW,
    contents: [
      {
        product_id: "bind9",
        version: "9.18.50",
        distro: false,
        provenance: "image-config",
      },
    ],
  });
});

test("a refused read is a message in place", async () => {
  mockApi({
    "GET /products": () => [BIND, IMAGE],
    "GET /images/builds": () => [],
    "POST /images/contents": () => EMPTY,
    "POST /images/read": () => ({
      ...EMPTY,
      image_read: {
        digest: null,
        provider_name: "Docker Hub",
        read_at: null,
        message: "Docker Hub refused the read: try again after 14:00 UTC.",
      },
    }),
  });
  renderApp("/catalog/bind9-image?tab=builds");
  await userEvent.click(
    await screen.findByRole(
      "button",
      { name: "Read from image" },
      { timeout: 2000 },
    ),
  );
  expect(
    await screen.findByText(
      "Docker Hub refused the read: try again after 14:00 UTC.",
    ),
  ).toBeInTheDocument();
});

test("a repeated tag asks each copy for its digest", async () => {
  mockApi({
    "GET /products": () => [BIND, IMAGE],
    "GET /images/builds": () => [],
    "POST /images/contents": () => EMPTY,
  });
  renderApp("/catalog/bind9-image?tab=builds");
  await screen.findByRole(
    "button",
    { name: "Read from image" },
    { timeout: 2000 },
  );
  expect(
    screen.queryByText(/required: 9.18 is recorded more than once/),
  ).toBeNull();
  await userEvent.click(screen.getByRole("button", { name: "Add build" }));
  const tags = screen.getAllByLabelText("Tag");
  await userEvent.type(tags[1], "9.18");
  expect(
    screen.getAllByText("Digest (required: 9.18 is recorded more than once)"),
  ).toHaveLength(2);
  expect(
    screen.getAllByText(
      "Give each copy of 9.18 its digest, or use Read from image for the current one.",
    ),
  ).toHaveLength(2);
});

const catalogBuild = (digest: string, label: string, version: string) => ({
  product_id: "bind9-image",
  image_name: "bind9",
  source: "external",
  tag: "9.18",
  digest,
  label,
  reference: `bind9:${label}`,
  build_date: null,
  contents: [
    {
      product_id: "bind9",
      product_name: "BIND",
      version,
      distro: false,
      origin: "base",
      from_build: `bind9:${label}`,
    },
  ],
  chain_problem: null,
});

test("a service picks a copy by its digest", async () => {
  const service = {
    service_id: "dns",
    display_name: "DNS",
    team_id: "unassigned",
    jira_component: null,
    customer_facing: "not_assessed",
    assessment: ASSESSMENT,
    component_profiles: [
      {
        profile_id: "dns-software",
        display_name: "Default",
        containers: [
          { name: "named", image: { product_id: "bind9-image", tag: "9.18" } },
        ],
        installations: [],
        chart_installations: [],
      },
    ],
    instances: [
      {
        instance_id: "dns-a",
        display_name: "DNS A",
        hosting_platform_id: "vm",
        component_profile_id: "dns-software",
        environment: null,
        container_builds: {},
      },
    ],
    meta: META,
  };
  const api = mockApi({
    "GET /services/dns": () => service,
    "GET /images/builds": () => [
      catalogBuild(OLD, "9.18 @ sha256:aaa100000000…", "9.18.20"),
      catalogBuild(NEW, "9.18 @ sha256:bbb200000000…", "9.18.50"),
    ],
    "POST /changes/preview": () => ({
      ...PREVIEW,
      target_type: "service",
      target_id: "dns",
      impacts: [],
    }),
    "POST /changes/save": () => ({ revision: 3 }),
  });
  renderApp("/edit/service/dns?tab=software");
  const region = await screen.findByRole("region", { name: "Containers" });
  const select = within(region).getByLabelText("Default build of named");
  await waitFor(() =>
    expect(
      within(select)
        .getAllByRole("option")
        .map((o) => o.textContent),
    ).toEqual([
      "9.18 @ sha256:aaa100000000…",
      "9.18 @ sha256:bbb200000000…",
      "New build…",
    ]),
  );
  // No digest runs the copy listed first.
  expect(select).toHaveValue(`9.18@${OLD}`);
  await userEvent.selectOptions(select, `9.18@${NEW}`);
  await userEvent.click(screen.getByRole("button", { name: "Save" }));
  await waitFor(() =>
    expect(api.find("POST", "/changes/preview")).toHaveLength(1),
  );
  const body = api.find("POST", "/changes/preview")[0].body as {
    payload: { component_profiles: { containers: unknown }[] };
  };
  expect(body.payload.component_profiles[0].containers).toEqual([
    {
      name: "named",
      image: { product_id: "bind9-image", tag: "9.18", digest: NEW },
    },
  ]);
});

test("an older copy lists the host commands, and a read of the current digest is not taken for it", async () => {
  const api = mockApi({
    "GET /products": () => [
      BIND,
      {
        ...IMAGE,
        builds: [
          build(null, [
            {
              product_id: "bind9",
              version: "9.18.20",
              distro: false,
              provenance: "manual",
            },
          ]),
          build(NEW),
        ],
      },
    ],
    "GET /images/builds": () => [],
    "POST /images/contents": () => EMPTY,
    "POST /images/read": () => ({
      ...EMPTY,
      distro: {
        name: "Alpine Linux",
        version: "3.24",
        distro: true,
        reason: "From the image's build steps",
        product_id: null,
        product_name: null,
        state: "not_in_catalog",
        existing_installation_id: null,
        existing_version: null,
        lifecycle_source: null,
        source: "build_steps",
        hover: "x",
      },
      image_read: {
        digest: NEW,
        provider_name: "Docker Hub",
        read_at: "2026-12-31T12:00:00Z",
        message: null,
      },
    }),
  });
  renderApp("/catalog/bind9-image?tab=builds");
  const reads = await screen.findAllByRole(
    "button",
    { name: "Read from image" },
    { timeout: 2000 },
  );
  // The pin hint shows until a reading offers the distro.
  expect(
    screen.getByText(/No content is marked as the distro/),
  ).toBeInTheDocument();
  await userEvent.click(
    screen.getByText("Read it on a host that runs this copy"),
  );
  expect(
    screen.getByText(
      "docker image inspect --format '{{index .RepoDigests 0}}' internetsystemsconsortium/bind9:9.18",
    ),
  ).toBeInTheDocument();
  expect(
    screen.getByText(
      "docker history --no-trunc --format '{{.CreatedBy}}' internetsystemsconsortium/bind9:9.18",
    ),
  ).toBeInTheDocument();
  expect(
    screen.getByRole("link", {
      name: "Reading a copy from a running deployment",
    }),
  ).toHaveAttribute("href", "/help#copies-from-a-host");

  await userEvent.click(reads[0]);
  await waitFor(() => expect(api.find("POST", "/images/read")).toHaveLength(1));
  expect(
    await screen.findByText(
      /already on another copy: give this copy the digest it runs/,
    ),
  ).toBeInTheDocument();
  expect(screen.getAllByPlaceholderText("sha256:…")[0]).toHaveValue("");
  expect(screen.queryByText(/No content is marked as the distro/)).toBeNull();
});

test("a build-steps variable matching no catalog product links to add it there", async () => {
  mockApi({
    "GET /products": () => [IMAGE],
    "GET /images/builds": () => [],
    "POST /images/contents": () => EMPTY,
    "POST /images/read": () => ({
      ...EMPTY,
      read_from_image: [
        {
          product_id: null,
          product_name: "bind9",
          version: "9.18.50",
          variable: "BIND9_VERSION",
          instruction: "ARG",
          reason:
            "ARG BIND9_VERSION=9.18.50 in 9.18's build steps, read 2026-12-31",
          state: "not_in_catalog",
          existing_installation_id: null,
          existing_version: null,
          newer: false,
        },
      ],
      image_read: {
        digest: NEW,
        provider_name: "Docker Hub",
        read_at: "2026-12-31T12:00:00Z",
        message: null,
      },
    }),
  });
  renderApp("/catalog/bind9-image?tab=builds");
  await userEvent.click(
    await screen.findByRole(
      "button",
      { name: "Read from image" },
      { timeout: 2000 },
    ),
  );
  const box = await screen.findByRole("group", {
    name: "Read from the image 9.18",
  });
  expect(
    within(box).getByRole("link", { name: "Add bind9 to the catalog" }),
  ).toHaveAttribute("href", "/catalog/new?name=bind9&find=1");
  expect(within(box).queryByRole("checkbox")).toBeNull();
  expect(within(box).queryByRole("button", { name: "Set ticked" })).toBeNull();
});

test("a distro's add link opens a new product marked Operating system", async () => {
  mockApi({
    "POST /products/suggest-id": () => ({ product_id: "alpine-linux" }),
  });
  renderApp("/catalog/new?name=Alpine%20Linux&find=1&os=1");
  expect(await screen.findByLabelText("Name")).toHaveValue("Alpine Linux");
  expect(
    screen.getByRole("checkbox", { name: /Operating system/ }),
  ).toBeChecked();
});

test("a copy's short digest stays readable when the row turns it into an icon to fit", () => {
  const image = {
    tag: "9.18",
    build_label: "9.18 @ sha256:aaa100000000…",
    update_to: null,
    newer_line_tag: null,
    image_source: "external",
  } as unknown as EvaluatedBaseImage;
  render(
    <QueryClientProvider client={new QueryClient()}>
      <TooltipProvider>
        <table data-fit-icons="" className="group/table">
          <tbody>
            <tr>
              <td>
                <ImageTagCell image={image} />
              </td>
            </tr>
          </tbody>
        </table>
      </TooltipProvider>
    </QueryClientProvider>,
  );
  // Fit step 3 hides the text visually only (sr-only); the hover and name keep the label.
  expect(screen.getByText("@ sha256:aaa100000000…")).toBeInTheDocument();
  expect(
    screen.getByLabelText(/^9\.18 @ sha256:aaa100000000…\./),
  ).toBeInTheDocument();
});
