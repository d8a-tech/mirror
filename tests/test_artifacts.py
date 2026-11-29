import unittest

from mirror.artifacts import parse_image_ref


class ParseImageRef(unittest.TestCase):
    def test_docker_hub_official(self):
        ref = parse_image_ref("busybox:1.28")
        self.assertEqual((ref.registry, ref.repository, ref.tag, ref.digest), ("docker.io", "library/busybox", "1.28", None))
        self.assertEqual(ref.destination("ghcr.io/o/mirror"), "ghcr.io/o/mirror/docker.io/library/busybox:1.28")

    def test_docker_hub_user_default_tag(self):
        ref = parse_image_ref("bitnami/kubectl")
        self.assertEqual((ref.registry, ref.repository, ref.tag), ("docker.io", "bitnami/kubectl", "latest"))

    def test_registry_with_digest(self):
        ref = parse_image_ref("quay.io/jetstack/cert-manager-controller:v1.18.2@sha256:abc")
        self.assertEqual(ref.source, "quay.io/jetstack/cert-manager-controller@sha256:abc")
        self.assertEqual(ref.destination("p"), "p/quay.io/jetstack/cert-manager-controller:v1.18.2")

    def test_registry_with_port(self):
        ref = parse_image_ref("localhost:5000/app")
        self.assertEqual((ref.registry, ref.repository, ref.tag), ("localhost:5000", "app", "latest"))


if __name__ == "__main__":
    unittest.main()
