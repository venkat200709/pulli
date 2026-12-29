package pulli.s3_require_tls

buckets contains bucket if {
	some bucket in input.planned_values.root_module.resources
	bucket.type == "aws_s3_bucket"
}

denies_plain_http(bucket) if {
	some link in input.configuration.root_module.resources
	link.type == "aws_s3_bucket_policy"
	bucket.address in link.expressions.bucket.references
	some attached in input.planned_values.root_module.resources
	attached.address == link.address
	some statement in json.unmarshal(attached.values.policy).Statement
	statement.Effect == "Deny"
	everyone(statement.Principal)
	some action in as_array(statement.Action)
	action in {"s3:*", "*"}
	covers_bucket_and_objects(as_array(statement.Resource))
	object.keys(statement) & {"NotPrincipal", "NotAction", "NotResource"} == set()
	statement.Condition == {"Bool": {"aws:SecureTransport": "false"}}
}

everyone("*")

everyone(principal) if principal.AWS == "*"

covers_bucket_and_objects(resources) if "*" in resources

covers_bucket_and_objects(resources) if {
	some bucket in resources
	sprintf("%s/*", [bucket]) in resources
}

as_array(value) := value if is_array(value)

as_array(value) := [value] if is_string(value)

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
