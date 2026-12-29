package pulli.s3_no_public_principal

import data.pulli.anyone
import data.pulli.s3

names_who_may_use(bucket) if {
	s3.readable(bucket)
	every statement in s3.statements(bucket) {
		not anyone.allows(statement)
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
