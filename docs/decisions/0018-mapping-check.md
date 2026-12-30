# 0018: The mapping against open sources

Date: 30 December 2026. Status: accepted.

**Claude did this check. It is not a review by a person, and `reviewed_by` stays empty.** The official PDF was not used, because it needs a sign-up. No text of CIS is stored here. The words below are ours.

## Result

All 32 entries carry the right numbers, for v7.1.0 and for v5.0.0. Nine entries had a rule that gave a wrong answer in rare cases, and are corrected. One summary promised too much, and one entry had left out what Pulli does not see. Five numbers need a decision by a person, at the end of this page.

## Sources

| | Source | What it confirms |
|---|---|---|
| T | Tenable's audit lists for v7.1.0, [level 1](https://www.tenable.com/audits/CIS_Amazon_Web_Services_Foundations_v7.1.0_L1) and [level 2](https://www.tenable.com/audits/CIS_Amazon_Web_Services_Foundations_v7.1.0_L2) | Number and subject of all 94 controls |
| P | The list inside [Prowler 5.55.0](https://pypi.org/project/prowler/) that names v7.1.0, and its list for v5.0.0 | Number, subject and the steps of the audit |
| A | [AWS Security Hub](https://docs.aws.amazon.com/securityhub/latest/userguide/cis-aws-foundations-benchmark.html) | Numbers of v5.0.0, and what AWS itself tests |

T and P are made by two different companies and agree on all 94 numbers of v7.1.0.

## Every entry

"Same" means that the rule tests what the audit steps ask for, as far as Terraform shows it.

| Entry | v7.1.0 | v5.0.0 | Confirmed by | Rule against control |
|---|---|---|---|---|
| `s3-block-public-access` | 3.1.4 | 2.1.4 | T P A | Same, for the bucket. The setting of the account is not visible |
| `s3-require-tls` | 3.1.1 | 2.1.1 | T P A | Stricter, see below |
| `s3-encrypt-with-managed-key` | 3.1.5 | | T P | Stricter, see below |
| `s3-no-public-principal` | 2.21 | | T P | Corrected, see below |
| `kms-rotate-keys` | 4.6 | 3.6 | T P A | Corrected |
| `kms-no-public-principal` | 2.21 | | T P | Corrected, see below |
| `iam-no-full-admin` | 2.14 | 1.15 | T P | Corrected. Stricter: also policies that nobody has yet, and `NotAction` |
| `iam-users-through-groups` | 2.13 | 1.14 | T P A | Corrected |
| `iam-no-cloudshell` | 2.20 | 1.21 | T P A | Corrected |
| `iam-password-length` | 2.8 | 1.7 | T P A | Same |
| `iam-password-reuse` | 2.9 | 1.8 | T P A | Same |
| `ec2-imdsv2` | 6.7 | 5.7 | T P A | Same |
| `ec2-instance-role` | 2.16 | 1.17 | T P | Corrected |
| `ec2-encrypt-volumes` | 6.1.1 | 5.1.1 | T P A | Narrower, see below |
| `sg-no-admin-ports-ipv4` | 6.3 | 5.3 | T P A | Same for 22 and 3389. Other ports for administration depend on the company |
| `sg-no-admin-ports-ipv6` | 6.4 | 5.4 | T P A | Same, with the same limit |
| `sg-no-public-file-sharing` | 6.1.2 | 5.1.2 | T P | Same |
| `vpc-flow-logs` | 4.7 | 3.7 | T P A | Same |
| `vpc-closed-default-group` | 6.5 | 5.5 | T P A | Same |
| `vpc-no-admin-ports-in-acls` | 6.2 | 5.2 | T P A | Stricter: also IPv6 |
| `rds-encrypt-storage` | 3.2.1 | 2.2.1 | T P A | Same |
| `rds-minor-upgrades` | 3.2.2 | 2.2.2 | T P A | Same |
| `rds-not-public` | 3.2.3 | 2.2.3 | T P A | Narrower, see below |
| `rds-two-zones` | 3.2.4 | 2.2.4 | T P A | Same |
| `rds-deletion-protection` | 3.2.5 | | T P | Same |
| `efs-encrypt` | 3.3.1 | 2.3.1 | T P A | Same |
| `cloudtrail-all-regions` | 4.1 | 3.1 | T P A | Same |
| `cloudtrail-validate-logs` | 4.2 | 3.2 | T P A | Same |
| `cloudtrail-log-bucket-access` | 4.4 | 3.4 | T P A | Same. The summary promised a second bucket, which the control prefers and does not demand |
| `cloudtrail-encrypt-with-kms` | 4.5 | 3.5 | T P A | Same |
| `cloudtrail-object-writes` | 4.8 | 3.8 | T P A | Corrected |
| `cloudtrail-object-reads` | 4.9 | 3.9 | T P A | Corrected |

## What was corrected

Each row was seen with the real tools first, and has a fixture now.

| Entry | What was wrong | Proof | Fixture |
|---|---|---|---|
| `cloudtrail-object-writes`, `cloudtrail-object-reads` | A trail for one region passed, and so did a stopped one | P, and [S3.22 and S3.23](https://docs.aws.amazon.com/securityhub/latest/userguide/s3-controls.html) of AWS ask for a trail in all regions | `fail-one-region`, `fail-stopped` |
| `iam-users-through-groups`, `iam-no-full-admin`, `iam-no-cloudshell` | Rights given with `aws_iam_user_policy_attachments_exclusive` or its twin for groups were not seen | The resource attaches policies like the others | `fail-attached-exclusive`, `fail-user-exclusive`, `fail-group-exclusive` |
| `kms-rotate-keys` | A key that rotates every seven years passed | T and P speak of every year, and [AWS](https://docs.aws.amazon.com/kms/latest/APIReference/API_EnableKeyRotation.html) allows up to 2,560 days | `fail-seven-years` |
| `s3-no-public-principal`, `kms-no-public-principal` | A policy for a fixed range of addresses counted as open to everyone | T and P accept limits to a network. [AWS](https://docs.aws.amazon.com/AmazonS3/latest/userguide/access-control-block-public-access.html) draws the line at `/8` for IPv4 and `/32` for IPv6, and so does Pulli now | `pass-office-address`, `fail-half-of-the-internet`, `fail-wide-ipv6` |
| `ec2-instance-role` | An instance profile without a role passed | P names this case | `fail-profile-without-role` |

Also corrected: 6.1.1 has a second place in the mapping, under "not visible from code", for the setting of the region. S3.22 and S3.23 stand next to 4.8 and 4.9. AWS leaves them out of its table and names them on their own pages, so `controls/published.yaml` keeps them apart.

## For a person with the PDF

| Number | Question | What Pulli does now, and why |
|---|---|---|
| 3.1.5 | Must every bucket use a KMS key, or only where the data calls for it? | Every bucket, except those that receive access logs. The open sources call it a choice to make on purpose. The strict answer is the safe one |
| 3.2.3 | Must a database without a public address also stay out of public subnets, with a closed firewall? | Only the address counts, as in Prowler and Security Hub. What Pulli builds itself sits in private subnets, and the map names an open firewall |
| 6.1.1 | Do encrypted disks count when the setting of the region is off? | They count for the stack. The setting is listed as not visible |
| 3.1.1 | Is a rule enough that asks for a TLS version, or that names only the objects? | No. Pulli wants plain HTTP refused for the bucket and its objects, as in the example of AWS. The open sources accept both |
| 2.21 | Which conditions limit a policy for everyone well enough? | A known account, principal, organisation, network or range of addresses |

For the other 26 entries a look at number and subject is enough.
