import unittest
from pathlib import Path

from cicdlab.manifests import AppConfig, all_manifests, check_manifest

ROOT = Path(__file__).resolve().parents[1]


class TestManifests(unittest.TestCase):
    def test_bundle_covers_all_four_tools(self):
        bundle = all_manifests()
        self.assertEqual(len(bundle), 8)
        for prefix in ("docker/", "kubernetes/", "terraform/", "argocd/"):
            self.assertTrue(any(k.startswith(prefix) for k in bundle), prefix)

    def test_all_rendered_manifests_pass_safety_checks(self):
        for path, text in all_manifests().items():
            self.assertEqual(check_manifest(path, text), [], path)

    def test_deployment_safety_defaults(self):
        text = all_manifests()["kubernetes/deployment.yaml"]
        for needle in ("runAsNonRoot: true", "readOnlyRootFilesystem: true",
                       "allowPrivilegeEscalation: false", "readinessProbe",
                       "livenessProbe", "maxUnavailable: 0",
                       "ghcr.io/example/demo-api:0.1.0"):
            self.assertIn(needle, text)
        self.assertNotIn(":latest", text)

    def test_dockerfile_non_root_multistage_healthcheck(self):
        text = all_manifests()["docker/Dockerfile"]
        self.assertIn("AS builder", text)
        self.assertIn("USER app", text)
        self.assertIn("HEALTHCHECK", text)

    def test_argocd_gitops_shape(self):
        text = all_manifests()["argocd/application.yaml"]
        self.assertIn("kind: Application", text)
        self.assertIn("selfHeal: true", text)
        self.assertIn("example", text)               # placeholder, no real repo

    def test_terraform_is_provider_free_concept(self):
        text = all_manifests()["terraform/main.tf"]
        self.assertIn("required_version", text)
        self.assertNotIn("access_key", text)
        self.assertNotIn("secret_key", text)

    def test_config_validation(self):
        with self.assertRaises(ValueError):
            AppConfig(name="Bad_Name")
        with self.assertRaises(ValueError):
            AppConfig(tag="latest")
        with self.assertRaises(ValueError):
            AppConfig(port=70000)
        with self.assertRaises(ValueError):
            AppConfig(replicas=0)
        with self.assertRaises(ValueError):
            AppConfig(image="ghcr.io/example/app:1.0")

    def test_custom_config_propagates(self):
        bundle = all_manifests(AppConfig(name="orders", tag="2.0.0", replicas=3))
        self.assertIn("orders", bundle["kubernetes/deployment.yaml"])
        self.assertIn(":2.0.0", bundle["kubernetes/deployment.yaml"])
        self.assertIn("replicas: 3", bundle["kubernetes/deployment.yaml"])

    def test_templates_on_disk_match_renderers(self):
        for rel, text in all_manifests().items():
            on_disk = (ROOT / "templates" / rel).read_text()
            self.assertEqual(on_disk, text, rel)

    def test_no_secrets_anywhere_in_templates(self):
        for path in (ROOT / "templates").rglob("*"):
            if path.is_file():
                problems = check_manifest(str(path), path.read_text())
                self.assertEqual(problems, [], str(path))


if __name__ == "__main__":
    unittest.main()
