package pulli.s3

import data.pulli.policy
import data.pulli.stack

buckets := stack.of("aws_s3_bucket")

policies(bucket) := policy.texts(bucket, "aws_s3_bucket_policy", "bucket")

keeps_access_logs(bucket) if count(stack.beside("aws_s3_bucket_logging", "target_bucket", bucket)) > 0

keeps_access_logs(bucket) if {
	some other in buckets
	bucket.address in stack.linked(other, "logging.target_bucket")
}
