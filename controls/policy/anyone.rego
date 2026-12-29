package pulli.anyone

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
	"kms:calleraccount",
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

allows(statement) if {
	statement.Effect == "Allow"
	s3.everyone(statement.Principal)
	not limited(statement)
}

allows(statement) if {
	statement.Effect == "Allow"
	statement.NotPrincipal
}
