package pulli.s3

resources := input.planned_values.root_module.resources

buckets contains bucket if {
	some bucket in resources
	bucket.type == "aws_s3_bucket"
}

written := input.configuration.root_module.resources

block_of(address) := regex.replace(address, `\[[^\]]*\]`, "")

expressions(resource) := block.expressions if {
	some block in written
	block.address == block_of(resource.address)
}

inside(resource) := {resource.address: object.get(resource.values, "policy", "unknown") |
	expressions(resource).policy
}

beside(bucket) := {policy.address: policy.values.policy |
	some policy in resources
	policy.type == "aws_s3_bucket_policy"
	policy.values.bucket == bucket.values.bucket
}

policies(bucket) := object.union(inside(bucket), beside(bucket))

readable(bucket) if {
	every _, text in policies(bucket) {
		json.is_valid(text)
	}
}

statements(bucket) := {statement |
	some text in policies(bucket)
	some statement in as_array(json.unmarshal(text).Statement)
}

everyone("*")

everyone(principal) if "*" in as_array(principal.AWS)

as_array(value) := value if is_array(value)

as_array(value) := [value] if not is_array(value)

finding(check, bucket, message) := {
	"msg": sprintf("%s %s", [bucket.address, message]),
	"details": {"check": check, "resource": bucket.address},
}
