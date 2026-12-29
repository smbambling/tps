import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { mockApi, renderApp } from "./helpers";

// D-71: a Dockerfile's FROM lines, each ticked by the user, on a custom build (D-73).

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

// D-73: a custom image's build reads its base build and build stages from the Dockerfile.
const AGE = product({
  product_id: "ops-age",
  display_name: "ops-age",
  package_type: "image",
  image_repository: "harbor.example.com/ops/age",
  image_source: "custom",
  builds: [
    {
      tag: "1.0",
      contents: [],
      base_build: { product_id: "alpine-image", tag: "3.19" },
      added_software: [],
      build_stages: [],
      build_date: null,
      digest: null,
    },
  ],
});

const PRODUCTS = [
  product({ product_id: "alpine", display_name: "Alpine Linux" }),
  product({ product_id: "alpine-image", display_name: "alpine", package_type: "image", image_repository: "docker.io/library/alpine" }),
  product({ product_id: "golang-image", display_name: "golang", package_type: "image", image_repository: "docker.io/library/golang" }),
  AGE,
];

const ref = (r: Record<string, unknown>) => ({
  stage_name: null, digest: null, registry: null, product_id: null, product_name: null,
  existing_installation_id: null, existing_tag: null, note: null, repository: null, pull_name: null, tag: null, role: null,
  ...r,
});

const READ = {
  references: [
    ref({
      line: 3, written: "FROM golang:${GO}-alpine3.20 AS builder", stage_index: 0, stage_name: "builder", kind: "image",
      reference: "golang:1.23-alpine3.20", repository: "docker.io/library/golang", pull_name: "golang",
      tag: "1.23-alpine3.20", role: "build", product_id: "golang-image", product_name: "golang", state: "new",
    }),
    ref({
      line: 6, written: "FROM alpine:3.20", stage_index: 1, kind: "image", reference: "alpine:3.20",
      repository: "docker.io/library/alpine", pull_name: "alpine", tag: "3.20", role: "final",
      product_id: "alpine-image", product_name: "alpine", state: "differs",
      existing_installation_id: "base", existing_tag: "3.19",
    }),
    ref({
      line: 8, written: "FROM bitnami/kubectl:1.31", stage_index: 2, kind: "image", reference: "bitnami/kubectl:1.31",
      repository: "docker.io/bitnami/kubectl", pull_name: "bitnami/kubectl", tag: "1.31", role: "build", state: "not_in_catalog",
    }),
    ref({ line: 9, written: "FROM scratch", stage_index: 3, kind: "scratch", reference: "scratch", state: "no_image",
      note: "FROM scratch starts from an empty image: no base image." }),
  ],
  notes: [],
};

test("ticked FROM lines set the custom build's base build and build stages", async () => {
  const api = mockApi({
    "GET /products": () => PRODUCTS,
    "GET /images/builds": () => [],
    "POST /images/dockerfile": () => READ,
    "POST /changes/preview": () => ({
      target_type: "software_product", target_id: "ops-age", operation: "upsert", base_revision: 2,
      diffs: [{ path: "builds", change_type: "modified", old_value: [], new_value: [] }],
      impacts: [{ code: "x", severity: "warning", message: "check", affected_ids: [] }],
    }),
  });
  renderApp("/catalog/ops-age?tab=builds");
  await userEvent.click(await screen.findByRole("button", { name: /Read a Dockerfile/ }));
  const dialog = await screen.findByRole("dialog", { name: "Read a Dockerfile" });
  expect(within(dialog).getByRole("button", { name: "Read" })).toBeDisabled();
  await userEvent.type(within(dialog).getByLabelText("Dockerfile text"), "FROM alpine:3.20");
  await userEvent.click(within(dialog).getByRole("button", { name: "Read" }));
  await within(dialog).findByRole("region", { name: "Base images in the Dockerfile" });
  expect(api.find("POST", "/images/dockerfile")[0].body).toMatchObject({
    text: "FROM alpine:3.20",
    base_images: [{ installation_id: "base", product_id: "alpine-image", tag: "3.19", role: "final" }],
  });

  // Nothing is added until ticked; scratch and images not in the catalog have no checkbox.
  expect(within(dialog).getByRole("button", { name: "Add ticked" })).toBeDisabled();
  expect(within(dialog).queryByLabelText(/^Add scratch/)).toBeNull();
  expect(within(dialog).getByRole("link", { name: "Add bitnami/kubectl in the Catalog" })).toHaveAttribute(
    "href", "/catalog/new?type=image&image=bitnami%2Fkubectl",
  );
  expect(within(dialog).getByText(/In the draft as 3.19/)).toBeInTheDocument();

  await userEvent.click(within(dialog).getByLabelText("Add golang:1.23-alpine3.20 (stage builder)"));
  await userEvent.click(within(dialog).getByLabelText("Add alpine:3.20"));
  await userEvent.click(within(dialog).getByRole("button", { name: "Add 2 ticked" }));
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());

  await userEvent.click(screen.getByRole("button", { name: "Save" }));
  await waitFor(() => expect(api.find("POST", "/changes/preview")).toHaveLength(1));
  const builds = (api.find("POST", "/changes/preview")[0].body as { payload: { builds: Record<string, unknown>[] } }).payload.builds;
  expect(builds[0]).toMatchObject({
    base_build: { product_id: "alpine-image", tag: "3.20" },
    build_stages: [{ build: { product_id: "golang-image", tag: "1.23-alpine3.20" }, stage_name: "builder" }],
  });
});
