package pulli.s3_key_no_public_principal

import data.pulli.anyone
import data.pulli.s3

written := input.configuration.root_module.resources

named(bucket) := {address |
	some encryption in written
	encryption.type == "aws_s3_bucket_server_side_encryption_configuration"
	bucket.address in encryption.expressions.bucket.references
	walk(encryption.expressions.rule, [_, value])
	some address in value.kms_master_key_id.references
}

keys(bucket) := {key |
	some key in s3.resources
	key.type == "aws_kms_key"
	key.address in named(bucket)
} | {key |
	some alias in s3.resources
	alias.type == "aws_kms_alias"
	alias.address in named(bucket)
	some key in s3.resources
	key.type == "aws_kms_key"
	alias.values.target_key_id in {key.values.id, key.values.arn}
}

inside(key) := {key.address: object.get(key.values, "policy", "unknown") |
	some block in written
	block.address == key.address
	block.expressions.policy
}

beside(key) := {policy.address: object.get(policy.values, "policy", "unknown") |
	some policy in s3.resources
	policy.type == "aws_kms_key_policy"
	policy.values.key_id in {key.values.id, key.values.arn}
}

policies(key) := object.union(inside(key), beside(key))

lets_anyone_in(text) if not json.is_valid(text)

lets_anyone_in(text) if {
	some statement in s3.as_array(json.unmarshal(text).Statement)
	anyone.allows(statement)
}

open_policies(bucket) := {address |
	some key in keys(bucket)
	some address, text in policies(key)
	lets_anyone_in(text)
}

deny contains object.union(found, {"details": object.union(found.details, {"where": where})}) if {
	some bucket in s3.buckets
	some where in open_policies(bucket)
	found := s3.finding("pulli.s3_key_no_public_principal", bucket, sprintf("uses a key that %s opens to anyone", [where]))
}

warn contains s3.finding("pulli.s3_key_no_public_principal", bucket, "uses no key that is open to anyone") if {
	some bucket in s3.buckets
	count(open_policies(bucket)) == 0
}
