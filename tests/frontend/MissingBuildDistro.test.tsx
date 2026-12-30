import { screen, within } from "@testing-library/react";

import { META, mockApi, renderApp } from "./helpers";

// D-73: Missing data's Base image distro unknown reads builds services run; the fix opens the
// image's Builds in the Catalog.

beforeEach(() => sessionStorage.clear());

test("Missing data lists a build with no known distro, its service and instances, linking to the Catalog", async () => {
  const empty = { count: 0, total: 0, records: [] };
  mockApi({
    "GET /report/missing-data": () => ({
      meta: META,
      q: null,
      support_dates: { ...empty, installation_count: 0, installation_total: 0, versions: [] },
      criticality: empty,
      other_dimensions: empty,
      jira_component: empty,
      customer_facing: empty,
      base_image_distro: {
        count: 1,
        total: 1,
        records: [
          {
            record_id: "irrd",
            display_name: "IRRd",
            team_name: "Ops",
            instance_names: ["irrd-iad", "irrd-sea"],
            product_id: "postgres-image",
            tag: "16.4",
            reference: "postgres:16.4",
            container: "postgres",
          },
        ],
      },
    }),
  });
  renderApp("/missing-data");
  const panel = await screen.findByRole("region", { name: /^Base image distro unknown/ });
  expect(within(panel).getAllByRole("columnheader").map((h) => h.textContent)).toEqual(
    expect.arrayContaining(["Service", "Container", "Build", "Instances"]),
  );
  // D-74: the set's container running the build.
  expect(within(panel).getAllByRole("row")[1]).toHaveTextContent("IRRdpostgrespostgres:16.4");
  expect(panel).toHaveTextContent("postgres:16.4");
  expect(panel).toHaveTextContent("irrd-iad, irrd-sea");
  expect(within(panel).getByRole("link", { name: "IRRd" })).toHaveAttribute("href", "/services/irrd");
  expect(within(panel).getByRole("link", { name: "Record the distro of postgres:16.4 in the Catalog" })).toHaveAttribute(
    "href",
    "/catalog/postgres-image?tab=builds",
  );
});
