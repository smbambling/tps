--
-- PostgreSQL database dump
--

\restrict qfv2xMl9dzUTbadSJrdrVj4tGfIokZNef15IzKogJHnG96DathX0BHgQElR4hpt

-- Dumped from database version 17.12 (Debian 17.12-1.pgdg13+1)
-- Dumped by pg_dump version 17.12 (Debian 17.12-1.pgdg13+1)

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET transaction_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

--
-- Data for Name: teams; Type: TABLE DATA; Schema: public; Owner: -
--

INSERT INTO public.teams (team_id, display_name, revision, created_by, created_at, updated_by, updated_at) VALUES ('development', 'Development', 1, 'local-user', '2026-12-24 15:32:00.106233+00', 'local-user', '2026-12-24 15:32:00.106233+00');
INSERT INTO public.teams (team_id, display_name, revision, created_by, created_at, updated_by, updated_at) VALUES ('operations', 'Operations', 1, 'local-user', '2026-12-24 15:32:48.29465+00', 'local-user', '2026-12-24 15:32:48.29465+00');


--
-- Data for Name: services; Type: TABLE DATA; Schema: public; Owner: -
--



--
-- Data for Name: component_profiles; Type: TABLE DATA; Schema: public; Owner: -
--



--
-- Data for Name: platforms; Type: TABLE DATA; Schema: public; Owner: -
--

INSERT INTO public.platforms (platform_id, display_name, category, platform_model, team_id, jira_component, assessment, revision, created_by, created_at, updated_by, updated_at) VALUES ('openshift-cluster', 'OpenShift', 'cluster', 'integrated', 'operations', 'openshift', '{"notes": null, "assessed_at": null, "staff_proficiency": "learning", "business_criticality": "critical", "documentation_coverage": "basic", "observability_coverage": "operational", "single_point_of_failure": "no"}', 2, 'local-user', '2026-12-24 15:37:43.931027+00', 'local-user', '2026-12-24 15:50:31.681437+00');


--
-- Data for Name: service_instances; Type: TABLE DATA; Schema: public; Owner: -
--



--
-- Data for Name: software_products; Type: TABLE DATA; Schema: public; Owner: -
--

INSERT INTO public.software_products (product_id, display_name, purpose, package_type, comparison_scope, lifecycle_source, release_source, chart_repo_url, chart_name, candidate_product_ids, revision, created_by, created_at, updated_by, updated_at) VALUES ('openshift', 'OpenShift', '', 'software', 'latest-stable', NULL, NULL, NULL, NULL, '[]', 1, 'local-user', '2026-12-24 15:46:24.328869+00', 'local-user', '2026-12-24 15:46:24.328869+00');


--
-- Data for Name: chart_installations; Type: TABLE DATA; Schema: public; Owner: -
--



--
-- Data for Name: report_snapshots; Type: TABLE DATA; Schema: public; Owner: -
--

INSERT INTO public.report_snapshots (snapshot_id, generated_at, assessment_date, payload, build_warnings, created_by) VALUES ('41f58dd6-2f4e-474d-bf4e-13b3201711b5', '2026-12-24 15:50:31.686589+00', '2026-12-24', '{"teams": [{"team_id": "development", "display_name": "Development"}, {"team_id": "operations", "display_name": "Operations"}, {"team_id": "unassigned", "display_name": "Unassigned"}], "products": [{"product_id": "openshift", "display_name": "OpenShift", "package_type": "software"}], "services": [], "platforms": [{"team_id": "operations", "category": "cluster", "sort_key": [3, 1, "9999-12-31", 1, "openshift"], "team_name": "Operations", "assessment": {"notes": null, "assessed_at": null, "staff_proficiency": "learning", "business_criticality": "critical", "documentation_coverage": "basic", "observability_coverage": "operational", "single_point_of_failure": "no"}, "expandable": false, "platform_id": "openshift-cluster", "display_name": "OpenShift", "installations": [{"kind": "software", "sort_key": [3, 1, "9999-12-31", 1, "openshift 4.20.1"], "update_to": null, "product_id": "openshift", "provenance": "manual", "is_os_layer": false, "currency_band": "gray", "installation_id": "openshift", "lifecycle_status": "unknown", "recorded_version": "4.20.1", "support_end_date": null, "support_end_rule": null, "version_complete": true, "evidence_validity": "unverified", "support_ends_band": "gray", "lifecycle_provider": null, "product_display_name": "OpenShift", "parent_installation_id": null, "owner_chart_installation_id": null}], "jira_component": "openshift", "platform_model": "integrated", "lifecycle_status": "unknown", "support_ends_band": "gray", "has_confirmed_update": false, "unknown_evidence_count": 1, "earliest_support_end_date": null}], "snapshot_id": "41f58dd6-2f4e-474d-bf4e-13b3201711b5", "generated_at": "2026-12-24T15:50:31.686589Z", "work_summaries": {"all": [], "feature": [], "unplanned": [], "maintenance": [], "maintenance_unplanned": []}, "assessment_date": "2026-12-24"}', '[]', 'local-user');


--
-- Data for Name: software_installations; Type: TABLE DATA; Schema: public; Owner: -
--

INSERT INTO public.software_installations (pk, installation_id, platform_id, profile_id, product_id, recorded_version, provenance, evidence_validity, owner_chart_installation_id, is_os_layer, recorded_lifecycle_phase, runtime_dependencies, assessment, "position") VALUES (1, 'openshift', 'openshift-cluster', NULL, 'openshift', '4.20.1', 'manual', 'unverified', NULL, false, NULL, '[]', '{"notes": null, "assessed_at": null, "staff_proficiency": "not_assessed", "business_criticality": "not_assessed", "documentation_coverage": "not_assessed", "observability_coverage": "not_assessed", "single_point_of_failure": "not_assessed"}', 0);


--
-- Name: software_installations_pk_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.software_installations_pk_seq', 1, true);


--
-- PostgreSQL database dump complete
--

\unrestrict qfv2xMl9dzUTbadSJrdrVj4tGfIokZNef15IzKogJHnG96DathX0BHgQElR4hpt

