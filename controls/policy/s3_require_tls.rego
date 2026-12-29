package pulli.s3_require_tls

import data.pulli.s3

denies_plain_http(bucket) if {
	count(s3.policies(bucket)) == 1
	some statement in s3.statements(bucket)
	statement.Effect == "Deny"
	s3.everyone(statement.Principal)
	some action in s3.as_array(statement.Action)
	action in {"s3:*", "*"}
	covers(bucket.values.arn, s3.as_array(statement.Resource))
	object.keys(statement.Condition) == {"Bool"}
	object.keys(statement.Condition.Bool) == {"aws:SecureTransport"}
	{lower(sprintf("%v", [value])) | some value in s3.as_array(statement.Condition.Bool["aws:SecureTransport"])} == {"false"}
}

covers(arn, named) if "*" in named

covers(arn, named) if {
	arn in named
	sprintf("%s/*", [arn]) in named
}

deny contains s3.finding("pulli.s3_require_tls", bucket, "accepts requests over plain HTTP") if {
	some bucket in s3.buckets
	not denies_plain_http(bucket)
}

warn contains s3.finding("pulli.s3_require_tls", bucket, "refuses requests over plain HTTP") if {
	some bucket in s3.buckets
	denies_plain_http(bucket)
}
