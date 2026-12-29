package pulli.s3_require_tls

resources := input.planned_values.root_module.resources

buckets contains bucket if {
	some bucket in resources
	bucket.type == "aws_s3_bucket"
}

denies_plain_http(bucket) if {
	some attached in resources
	attached.type == "aws_s3_bucket_policy"
	attached.values.bucket == bucket.values.bucket
	some statement in json.unmarshal(attached.values.policy).Statement
	statement.Effect == "Deny"
	everyone(statement.Principal)
	some action in as_array(statement.Action)
	action in {"s3:*", "*"}
	covers(bucket.values.arn, as_array(statement.Resource))
	object.keys(statement.Condition) == {"Bool"}
	object.keys(statement.Condition.Bool) == {"aws:SecureTransport"}
	{lower(sprintf("%v", [value])) | some value in as_array(statement.Condition.Bool["aws:SecureTransport"])} == {"false"}
}

everyone("*")

everyone(principal) if "*" in as_array(principal.AWS)

covers(arn, named) if "*" in named

covers(arn, named) if {
	arn in named
	sprintf("%s/*", [arn]) in named
}

as_array(value) := value if is_array(value)

as_array(value) := [value] if not is_array(value)

deny contains finding if {
	some bucket in buckets
	not denies_plain_http(bucket)
	finding := {
		"msg": sprintf("%s accepts requests over plain HTTP", [bucket.address]),
		"details": {"check": "pulli.s3_require_tls", "resource": bucket.address},
	}
}

warn contains finding if {
	some bucket in buckets
	denies_plain_http(bucket)
	finding := {
		"msg": sprintf("%s refuses requests over plain HTTP", [bucket.address]),
		"details": {"check": "pulli.s3_require_tls", "resource": bucket.address},
	}
}
