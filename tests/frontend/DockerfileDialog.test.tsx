import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { ASSESSMENT, mockApi, renderApp } from "./helpers";

// D-71: base images read from a Dockerfile's FROM lines, each ticked by the user.

beforeEach(() => sessionStorage.clear());

const blank = {
  provenance: "manual",
  evidence_validity: "unverified",
  owner_chart_installation_id: null,
  owner_image_installation_id: null,
  base_image: null,
  is_os_layer: false,
  recorded_lifecycle_phase: null,
  runtime_dependencies: [],
  assessment: ASSESSMENT,
};

const PLATFORM = {
  platform_id: "ops-age-image",
  display_name: "age",
  category: "image",
  platform_model: "layered",
  team_id: "unassigned",
  jira_component: null,
  purpose: "",
  assessment: ASSESSMENT,
  installations: [
    {
      ...blank,
      installation_id: "alpine-image",
      product_id: "alpine-image",
      base_image: { tag: "3.19", registry: null, digest: null, role: "final", stage_name: null },
    },
    { ...blank, installation_id: "alpine", product_id: "alpine", recorded_version: "3.19", owner_image_installation_id: "alpine-image", is_os_layer: true },
  ],
  meta: { revision: 2, created_by: "u", created_at: "", updated_by: "u", updated_at: "" },
};

const PRODUCTS = [
  { product_id: "alpine", display_name: "Alpine Linux", package_type: "software", image_repository: null },
  { product_id: "alpine-image", display_name: "alpine", package_type: "image", image_repository: "docker.io/library/alpine" },
  { product_id: "golang-image", display_name: "golang", package_type: "image", image_repository: "docker.io/library/golang" },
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
      existing_installation_id: "alpine-image", existing_tag: "3.19",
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

test("ticked FROM lines become base images: a new build stage and the final's tag updated", async () => {
  const api = mockApi({
    "GET /platforms/ops-age-image": () => PLATFORM,
    "GET /products": () => PRODUCTS,
    "POST /images/contents": () => ({ repository: null, tag: "", known: false, proposals: [], notes: [] }),
    "POST /images/dockerfile": () => READ,
    "POST /changes/preview": () => ({
      target_type: "platform", target_id: "ops-age-image", operation: "upsert", base_revision: 2,
      diffs: [{ path: "x", change_type: "added", old_value: null, new_value: 1 }],
      impacts: [{ code: "x", severity: "warning", message: "check", affected_ids: [] }],
    }),
  });
  renderApp("/edit/platform/ops-age-image?tab=software");
  await userEvent.click(await screen.findByRole("button", { name: /Read a Dockerfile/ }));
  const dialog = await screen.findByRole("dialog", { name: "Read a Dockerfile" });
  expect(within(dialog).getByRole("button", { name: "Read" })).toBeDisabled();
  await userEvent.type(within(dialog).getByLabelText("Dockerfile text"), "FROM alpine:3.20");
  await userEvent.click(within(dialog).getByRole("button", { name: "Read" }));
  await within(dialog).findByRole("region", { name: "Base images in the Dockerfile" });
  expect(api.find("POST", "/images/dockerfile")[0].body).toMatchObject({
    text: "FROM alpine:3.20",
    base_images: [{ installation_id: "alpine-image", product_id: "alpine-image", tag: "3.19", role: "final" }],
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

  expect(screen.getByRole("group", { name: "Base image golang:1.23-alpine3.20" })).toBeInTheDocument();
  expect(screen.getByRole("group", { name: "Base image alpine:3.20" })).toBeInTheDocument();

  await userEvent.click(screen.getByRole("button", { name: "Save" }));
  await waitFor(() => expect(api.find("POST", "/changes/preview")).toHaveLength(1));
  const items = (api.find("POST", "/changes/preview")[0].body as { payload: { installations: Record<string, unknown>[] } })
    .payload.installations;
  expect(items.find((i) => i.installation_id === "alpine-image")).toMatchObject({
    base_image: { tag: "3.20", role: "final" },
  });
  expect(items.find((i) => i.installation_id === "alpine")).toMatchObject({ owner_image_installation_id: "alpine-image" });
  expect(items.find((i) => i.product_id === "golang-image")).toMatchObject({
    installation_id: "golang-image",
    base_image: { tag: "1.23-alpine3.20", role: "build", stage_name: "builder" },
  });
});
