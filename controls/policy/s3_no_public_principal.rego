package pulli.s3_no_public_principal

import data.pulli.s3

limits := {
	"aws:principalaccount",
	"aws:principalarn",
	"aws:principalorgid",
	"aws:principalorgpaths",
	"aws:sourceaccount",
	"aws:sourcearn",
	"aws:sourcevpc",
	"aws:sourcevpce",
}

operators := {"StringEquals", "StringLike", "ArnEquals", "ArnLike"}

limited(statement) if {
	some operator, tests in statement.Condition
	operator in operators
	some key, value in tests
	lower(key) in limits
	every item in s3.as_array(value) {
		not startswith(item, "*")
	}
}

open_to_everyone(statement) if {
	statement.Effect == "Allow"
	s3.everyone(statement.Principal)
	not limited(statement)
}

open_to_everyone(statement) if {
	statement.Effect == "Allow"
	statement.NotPrincipal
}

names_who_may_use(bucket) if {
	s3.readable(bucket)
	every statement in s3.statements(bucket) {
		not open_to_everyone(statement)
	}
}

deny contains s3.finding("pulli.s3_no_public_principal", bucket, "has a policy that lets anyone in") if {
	some bucket in s3.buckets
	not names_who_may_use(bucket)
}

warn contains s3.finding("pulli.s3_no_public_principal", bucket, "has no policy that lets anyone in") if {
	some bucket in s3.buckets
	names_who_may_use(bucket)
}
