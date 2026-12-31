# 0021: Everyday words, and what belongs together

Date: 31 December 2026. Status: accepted.

After the third measurement we read the 33 prompts that Pulli never passed. About half cannot be passed by anybody who only reads the request: their check wants a label, a number or an unsafe setting that is not in it. The others showed that Pulli knows the words of AWS and not those of people, and that it builds parts without what makes them work together.

## What people say

| Decision | Reason | What would change it |
|---|---|---|
| Everyday words for one setting are known to code: "storage autoscaling", "applied immediately", "memory optimized" | The model took them for services, or not at all | A phrase that people use often |
| A count before a thing sets its number: "4 shards", "3 brokers" | The tested number stayed | Nothing planned |
| The operating system that a request names is the one that is looked up, with the publisher's own account number | It was silently Amazon Linux | A system that people ask for often |
| A Redis or Valkey cache is a replication group with that engine. A single node comes only for the words "cache cluster" | It was built as Memcached, which is another product | Nothing planned |
| A service with a name of its own, such as Security Hub, is added also when the model missed it. A sentence about rights does not count | The words leave no doubt | A name that people use for something else |
| A purpose names its service: "sign up and log in" is Cognito, "our Docker image as a web service" is ECS on Fargate behind a load balancer. The list is short, and each entry has words that switch it off | People say what something is for and not what AWS calls it. The model read three of 16 such requests as nothing at all | A purpose that people ask for often |
| What a purpose needs and Pulli does not build, such as a password that changes by itself, is named as left out | It would be missed on the first day | Building it |
| A name given after the full name of a kind adds that part, also when the model missed it | "The cloudwatch log group" with a name of its own was left out | Nothing planned |

## What belongs together

| Decision | Reason | What would change it |
|---|---|---|
| A function or a build goes inside the network when the request says so, or when it uses a database or a cache that is there | Outside, it cannot reach them | Nothing planned |
| It gets a security group without any way in. The database or cache lets that group in, on its own port | The same rule as for servers | Nothing planned |
| An added part brings the attachment that ties it to its neighbour, when only one neighbour fits | An address that is attached to nothing costs money and does nothing | Nothing planned |
| A server asked for with a public or an Elastic IP is open for HTTPS, and Pulli says so. The address goes to that server | A closed server with a public address is neither closed nor of use | Nothing planned |
| Common kinds without a tested example got one, 199 in all. They are planned together, and no check may be open | Most parts that failed had no example | A kind that people ask for and that has none |
| Servers named together with a load balancer are tied to it. It gets its own firewall group, a way in and a way to them | Otherwise it answers nobody and forwards to nothing | Requests that mean only some of the servers |
| A time in the request starts the one thing that can run, through EventBridge Scheduler | "Nightly" was silently left out | Requests with several jobs and times |
| An added part never uses the role or firewall group of another part. If it does, it gets its own from the tested example, with the rights that belong to it | AWS refuses a role that trusts another service, and only at the deploy | Nothing planned |
| A nested setting stays only if the tested example has it, the request says it, or it points at something in the stack | The model adds settings that need more, such as a watch without its target | A setting that people miss |
| An alarm gets the server and the topic that are there, and the topic a key that CloudWatch may use | With the key that AWS manages, the message never arrives | Nothing planned |
| A record points at the load balancer, distribution, site or address beside it | An example address leads nowhere | Nothing planned |
| An API, an upload or a queue calls the function beside it, with the right to do so from there only | Terraform is content without it, and nothing ever runs | Nothing planned |
| An API answers only callers that sign with AWS credentials, and the page says so | The request does not say who may call it | A request that names the callers |
| A function that writes back to the bucket it reads starts only for files in `uploads/`, and the page says so | Otherwise its own results start it again, without end and with a bill | Nothing planned |
| CloudFront may read its bucket, and nobody else may. The bucket gets a key of its own, because CloudFront cannot use the one that AWS manages | The site would answer "access denied" | Nothing planned |
| A load balancer that the public uses stands in two public zones, with HTTPS and a certificate | AWS refuses one zone, and plain text can be read on the way | A request that says HTTP |
| Three brokers get a third zone. A number that fits neither two nor three zones is rounded up | AWS wants the same number in each zone | Nothing planned |
| A size that nobody asked for is the size of the tested example | The model took sizes that AWS no longer sells or that cannot be encrypted | Nothing planned |
| What answers on a port inside the network, such as a data warehouse, lets the network in on that port | It stood there and nobody could reach it | A request that names who may reach it |
| New code reaches the servers in steps, and goes back when it fails, when the request asks for a rollout. The page says what the servers need for it | The model wrote the pipeline without the stage | Nothing planned |
| A backup plan names what stands beside it | It copied only what carries a certain tag, and nothing did | Nothing planned |
| A name that repeats the name of another part becomes a link to it | Terraform then builds them in the right order | Nothing planned |

## What it brought

50 public prompts were drawn before the work began. Nobody read them until the answers of both versions were judged. Each prompt ran three times, with the same model.

| | 0.10.0 | 0.11.0 | Difference |
|---|---|---|---|
| Passes, on the 50 unread prompts | 34 % (22 to 47) | 39 % (25 to 52) | 5 points (3 less to 12 more) |
| Plans and holds every check, on the same | 93 % | 93 % | none |
| Passes, on the 140 public prompts that we had read, each once | 54 % | 61 % | 8 points |

The difference on unread prompts can be chance. 5 of the 50 pass more often than before, and 1 less often. 30 never pass. The model alone passes 2 % (0 to 6).

So this round brought little that the benchmark can see. Most of it was made for what people say and for what AWS would refuse, and the public checks look at neither. Another round of the same kind would bring still less. A larger model is the next thing to try, and it needs a better computer or money.
