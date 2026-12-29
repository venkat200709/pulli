import unittest

from dots import evaluate

CONTROL = {
    "slug": "block", "numbers": {}, "applies_to": "aws_s3_bucket",
    "checks": [
        {"tool": "checkov", "id": "A", "resource": "aws_s3_bucket"},
        {"tool": "checkov", "id": "B", "resource": "aws_s3_bucket_public_access_block", "through": "bucket"},
    ],
}


def plan(*blocks):
    buckets = ["one", "two"]
    return {
        "planned_values": {"root_module": {"resources": [
            {"address": f"aws_s3_bucket.{name}", "mode": "managed", "type": "aws_s3_bucket", "values": {"bucket": name}}
            for name in buckets
        ] + [
            {"address": f"aws_s3_bucket_public_access_block.{name}", "mode": "managed",
             "type": "aws_s3_bucket_public_access_block", "values": {"bucket": literal}}
            for name, literal, _ in blocks
        ]}},
        "configuration": {"root_module": {"resources": [
            {"address": f"aws_s3_bucket_public_access_block.{name}",
             "expressions": {"bucket": {"references": references}}}
            for name, _, references in blocks
        ]}},
    }


def finding(check, resource, result="pass"):
    return {"tool": "checkov", "check": check, "resource": resource, "result": result}


def states(built, findings):
    return {dot["resource"]: dot["state"] for dot in evaluate([CONTROL], built, findings)}


class Dots(unittest.TestCase):
    def test_a_missing_result_never_holds(self):
        built = plan()
        self.assertEqual(states(built, [finding("A", "aws_s3_bucket.one")])["aws_s3_bucket.one"], "open")

    def test_a_block_counts_only_for_its_own_bucket(self):
        built = plan(("x", None, ["aws_s3_bucket.one.id", "aws_s3_bucket.one"]))
        findings = [
            finding("A", "aws_s3_bucket.one"), finding("A", "aws_s3_bucket.two"),
            finding("B", "aws_s3_bucket_public_access_block.x"),
        ]
        self.assertEqual(states(built, findings), {"aws_s3_bucket.one": "holds", "aws_s3_bucket.two": "open"})

    def test_a_bucket_named_by_text_is_linked(self):
        built = plan(("x", "two", []))
        findings = [finding("A", "aws_s3_bucket.two"), finding("B", "aws_s3_bucket_public_access_block.x")]
        self.assertEqual(states(built, findings)["aws_s3_bucket.two"], "holds")

    def test_one_failed_check_opens_the_dot(self):
        built = plan(("x", "one", []))
        findings = [finding("A", "aws_s3_bucket.one"), finding("B", "aws_s3_bucket_public_access_block.x", "fail")]
        self.assertEqual(states(built, findings)["aws_s3_bucket.one"], "open")

    def test_a_skipped_check_opens_the_dot(self):
        built = plan(("x", "one", []))
        findings = [finding("A", "aws_s3_bucket.one", "skip"), finding("B", "aws_s3_bucket_public_access_block.x")]
        self.assertEqual(states(built, findings)["aws_s3_bucket.one"], "open")


if __name__ == "__main__":
    unittest.main()
