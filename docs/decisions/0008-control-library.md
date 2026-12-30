# 0008: The control library

Date: 29 December 2026. Status: accepted.

Every control of both benchmarks has one place in `controls/mapping.yaml`: checked, not visible from code, or not covered yet. A test compares the numbers with the published lists, so none can go missing.

| | v7.1.0 | v5.0.0 |
|---|---|---|
| Controls in the benchmark | 94 | 63 |
| Checked by Pulli | 31 | 28 |
| Not visible from code | 26 | 19 |
| Not covered yet | 38 | 16 |

Control 2.21 in v7.1.0 is counted twice. Pulli reads the policies of buckets and keys, but not those of queues, topics, functions and secrets.

| Decision | Reason | What would change it |
|---|---|---|
| The numbers and check names of Prowler 5.55.0 and Security Hub are kept in `controls/published.yaml`, written by `scripts/published.py`. No CIS text is stored | The mapping must agree with both lists, and a test proves it. Phase 5 can watch the same file for changes | Nothing planned |
| A Checkov check is used only when it inspects all of what the control asks. Otherwise we write our own rule, and `replaces` names the Checkov check it stands in for | See the table below. Two answers to one question would confuse | A Checkov release that closes the gap |
| Our rules say what holds. Everything else is open | A rule that cannot be evaluated then opens the dot and never closes it | Nothing planned |
| The sandbox finds out which resource points at which, by value, after resolving the plan. Rules and Python read the same `links` | A bucket named through a local, a count or a literal is found in the same way, and there is one implementation | Nothing planned |
| Each counted resource gets its own made-up name | With a shared name, the policy of the first bucket also counted for the second | Nothing planned |
| Unknown values inside nested blocks are filled in only where the code sets them | Phase 0 left them open. A made-up default must never count as evidence | Nothing planned |
| The key of confidential data has its dots from the start | The request already decides that there will be a key | Nothing planned |

## Where Checkov answers a different question

| Control | Checkov | What it misses |
|---|---|---|
| SSH and remote desktop in security groups | `CKV_AWS_24`, `25`, `277` | Stops at the first rule that allows the group itself, so an open rule after it passes. Reads only `0.0.0.0/0`, not two halves of the internet. Does not tell IPv4 from IPv6 |
| Network ACLs | `CKV_AWS_231`, `232` | Looks at each rule alone, although the lowest number wins. Says nothing about the default ACL, which AWS leaves open |
| Flow logs | `CKV2_AWS_11` | Accepts a log that leaves out refused traffic |
| Full administrator rights | `CKV_AWS_62`, `274` | Misses `*:*`, `NotAction`, and rights that a role gets through a policy |
| Password reuse | `CKV_AWS_13` | Passes when the setting is missing |
| Key rotation | `CKV_AWS_7` | Gives no answer for keys that cannot rotate |
| Audit trail in every region | `CKV_AWS_67` | Passes for a trail that is stopped or that records only writes |

## Our reading, not yet reviewed by a person

Held against open sources on 30 December 2026, in [0018](0018-mapping-check.md).

- 6.1.1 is about encrypting volumes by default in the account. A stack shows its own volumes, so those must be encrypted, or the stack must turn on the default.
- 6.2 covers the default network ACL of every network. A stack that does not take it over keeps the open one.
- A range wider than `/8` in IPv4 or `/16` in IPv6 counts as the internet.
- 3.1.5 asks for KMS encryption. A bucket that receives S3 access logs must use AES256, because S3 cannot deliver logs to a bucket with a KMS key.
- `NotAction` that does not exclude IAM counts as full administrator rights, because such a role can give itself the rest.
