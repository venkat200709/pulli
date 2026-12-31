# Review

Weaknesses found by using Pulli as its three users: an engineer, a review panel and a recruiter. Worst first. Each entry says what was seen, not what was expected.

## Version 0.11.1, 31 December 2026

The 50 unread prompts of the fourth measurement were read after both versions were judged. One prompt passed with 0.10.0 and not with 0.11.0, and that was a fault.

### Found and fixed

| # | Fault | What happens now |
|---|---|---|
| 1 | "Auto snapshots" for a Lightsail server were taken out as a setting that nobody asked for, and nothing said so | A setting stays also when one of its values says what was asked, such as `AutoSnapshot` |
| 2 | "A Memcached cluster" was sent back with the question what it is for | An engine says enough. It is built, as with Redis |

### Still open

| # | Weakness | Plan |
|---|---|---|
| 1 | A name with a number, such as `order_intent_2`, is refused by services that take letters only | Names without numbers for those |
| 2 | 30 of the 50 prompts never pass. Most want a part or a detail that the 7B model leaves out | A larger model |

The open points of 0.11.0 below stay open.

## Version 0.11.0, 31 December 2026

What the 33 of 50 prompts lacked that 0.10.0 never passed. They were read after the third measurement. The decisions are in [0021](decisions/0021-everyday-words.md), the numbers in the [benchmark](../benchmark/README.md).

### Found and fixed

| # | What was wrong | How it was seen | What changed |
|---|---|---|---|
| 1 | Somebody asked for an Ubuntu server and got Amazon Linux. Nothing on the page said so | Reading the code of a run that failed the public check | Ubuntu, Debian, Red Hat, Windows Server and Amazon Linux 2 are looked up as asked |
| 2 | A function that reads the database stood outside the network and could not reach it | Number 3 of the open list of 0.10.0 | Functions and builds go inside when the request says so, or when what they read is there. They get a security group, the rights for it, and a way into the database |
| 3 | A build project could not write its logs, so its first build would have failed | Reading the tested example once more | The example has a log group and the right to it. Results go to the bucket when the request says so |
| 4 | Three brokers became two, because the network has two private subnets | A public prompt about Kafka | A third zone is added |
| 5 | A fixed address for a Lightsail server was made and never attached. The role of an Elastic Beanstalk server came without its rights | Two public prompts | What ties an added part to its neighbour comes along |
| 6 | "Storage autoscaling" became a group of servers | A public prompt about a database | Pulli knows this and other everyday words for one setting |
| 7 | A Route 53 record pointed at an example address while the load balancer stood beside it | Reading the code | It points at the load balancer, the CloudFront distribution, the site or the address in the same stack. A new zone beside one of these gets such a record |
| 8 | "us-east2" was not seen as a region | A public prompt with that slip | It is |
| 9 | A second, empty network stood beside the tested one | A request that named a network and a service that needs one | Only one is built |

Then we wrote 18 requests the way people talk, ran them and read every line of the answers. All but one planned and held every check, and still they had 15 faults that only AWS or the first use would have shown.

| # | What was wrong | What changed |
|---|---|---|
| 10 | Two servers stood behind a load balancer that forwarded to nothing, and no firewall rule let anybody in | Servers are tied to it, with a way in and a way to them |
| 11 | "Every night" was left out without a word | A schedule starts the job, function or build |
| 12 | A Redis cache became Memcached | It runs the engine that was asked for |
| 13 | "Copy every file to a second bucket" gave two buckets and no copies | Copies are set up, with versions on both sides and a key for encrypted files |
| 14 | A Batch job used the role of the network's flow log, Airflow and a migration used the firewall group of something else | Each added part has its own, with the rights that belong to it |
| 15 | An SFTP server became a virtual machine | It is AWS Transfer, with a user and a folder in the bucket |
| 16 | "Email me when the CPU is above 80 percent" gave a server and nothing else | An alarm, a topic, the mail address to fill in, and a key that lets the message through |
| 17 | A build could not read its source or write its results, a Glue job could not read its files | They get these rights, for that bucket only |
| 18 | App Runner got a watch that needs a second resource | Settings that nobody asked for are dropped |
| 19 | A server with a static public IP got none | It gets one, attached |
| 20 | A public website behind a load balancer had one zone, plain HTTP and no way in from the internet. AWS refuses one zone, and nobody could have opened the page | Two zones, HTTPS with a certificate and a way in |
| 21 | A queue that a function reads was forgotten beside a topic, and the page did not say so | It is built and calls the function |
| 22 | The policy that lets the database migration use the network was attached to the role of another part | It brings its own role |
| 23 | A budget with an email never passed, because Terraform names no line for a wrong value deep in a part | The value is found by its name |
| 24 | The page named parts as left out that were there under another word | Only words of the request count |

Then came 16 more, which name a purpose and hardly any service: "users should be able to sign up", "resize every picture that somebody uploads". Three were turned away with "this does not say what to build", and six built only a part of what was asked and did not say so.

| # | What was wrong | What changed |
|---|---|---|
| 25 | A login, a Docker image as a web service and mail from an own domain were not understood at all | Pulli knows what serves such a purpose: Cognito, ECS on Fargate behind a load balancer, SES |
| 26 | A web firewall, an API, a data warehouse and a build on every push were left out without a word | They are built |
| 27 | "Keep the database password somewhere safe" became a policy for the passwords of people | It is a secret in Secrets Manager. The change by itself is named as left out |
| 28 | A static website got a virtual machine | It gets a bucket and CloudFront |
| 29 | CloudFront had no right to read its bucket, and could not have opened the encrypted files | The bucket lets in this distribution only, with a key of its own that it may use |
| 30 | An API, an upload and a queue did not call the function | They do, each with the right to call it and nothing else |
| 31 | A pipeline could not start its build, workers of a Kubernetes cluster could not join it, a web firewall guarded nothing | They get the missing rights and the tie |
| 32 | A public web service and a website stood behind a load balancer that only the inside could reach | "Public", "website" and "from the internet" open it to everybody, for HTTPS only |
| 33 | A backup plan copied only what carries a certain tag, and the database beside it did not | It names what stands beside it, and the page says how to add the rest |
| 34 | The model took an old size for a data warehouse, and nobody could reach it | A size that nobody asked for is the tested one. The network can reach it, as with a database |
| 35 | A user pool came without a client, so no app could log anybody in | The client comes along |
| 36 | A name that the model gave to a value (`locals`), or a database called like its network, stopped a run. 4,400 random stacks found it | Both work. The random stacks run without an error, and 100 of them planned without one |

### Still open

| # | Weakness | Plan |
|---|---|---|
| 1 | A function inside the network reaches the internet and other AWS services only through a NAT gateway or endpoints. Pulli adds neither by itself, because AWS charges for them by the hour, and says so under "Left out" | The endpoints that the request needs, when somebody asks for them |
| 2 | The images are those for Intel and AMD processors, also when somebody asks for another one | A size that fits the processor |
| 3 | The words for a purpose are a short list. A purpose outside it depends on the model, which often reads nothing in it | More of them, from what people type |
| 4 | Some services come as a start and not as a whole: a GraphQL API has its table as a source but no queries for it, a migration has its server but no source and target, because only the person knows them | Ask for the missing part |
| 5 | Nothing here was built in a real AWS account. The plan and the checks run without one | The Live test covers what the emulator knows |

The open points of 0.10.0 below stay open, except number 3.

## Version 0.10.0, 31 December 2026

What the 90 public prompts that were already read still lacked. The decisions are in [0020](decisions/0020-as-asked.md), the numbers in the [benchmark](../benchmark/README.md).

### Found and fixed

| # | What was wrong | How it was seen | What changed |
|---|---|---|---|
| 1 | The model wrote a value that AWS does not know, and three more tries by the model did not help | 28 refused files, read one by one | Code corrects them from Terraform's own answer. 23 of the 28 plan after it |
| 2 | Terraform's list of allowed values was cut off after 300 characters, so the model was asked to choose from a list it could not see | The same files | The whole answer is passed on |
| 3 | A name or tag in quotes came out changed | Public checks that failed on nothing else | What stands in the request is written by code |
| 4 | "Two users" became one, and a connection between two networks had only one network | The list of parts next to the request | Code counts, and writes a second network with a range of its own |
| 5 | An added function could not read the bucket beside it | Number 7 of the open list below | It gets the rights that the request speaks of, and no others |
| 6 | A Fargate profile got a role that trusts servers. It planned, and would have failed in AWS | Reading the code of a run that had passed every check | A role trusts the service that uses it |
| 7 | An Elastic Beanstalk environment came with a server that nobody had asked for | A public prompt about a domain | Pulli knows that this service brings its own servers |
| 8 | A setting that would open a check cost the good addition beside it one of its tries | A NAT gateway that was right the first time and was rejected | The setting is given up at once, the addition stays |
| 9 | One wrong value deep inside a block cost the whole block | A build project "with secondary sources" that lost them | Only the smallest optional block around the value goes |
| 10 | A tested example with the label "private" lost its value "private" when it got another name | The test that plans every example | The example has another label |
| 11 | An added function got the right to every bucket, queue and table of the stack, also to the ones that the request kept apart from it | Reading the finished change once more | It reaches what the request names together with it. Only when the request names nothing, it reaches all of them |
| 12 | A bucket that the model wrote beside another service came without its locks, and cost that service its tries | An application version for Elastic Beanstalk that was given up | Such a bucket gets the tested parts of any other bucket |
| 13 | "The instance profile" became a server of that name | A public prompt about Elastic Beanstalk | It is built as an instance profile |
| 14 | A tested Lightsail instance looked up its zone, and nothing brought the lookup along. Four rounds later Pulli handed over a file that Terraform refuses | The last of the 90 known prompts | Every part now brings what it points to: lookups, roles, instance profiles, a database, a network. A test takes each of the 175 parts alone |
| 15 | Blocks with a digit in their name, such as `ec2_attributes`, were not seen, so a correction could cut out good settings | The same test | They are read like any other. The gate reads them too |
| 16 | A queue that somebody named was built as the queue for failed messages | The same test | The example begins with the queue itself |

### Still open

| # | Weakness | Plan |
|---|---|---|
| 1 | A service without a tested example is as good as the model. Rare ones often come out thin or are left out by name | A larger model, which can be set today, or more examples |
| 2 | Few of the added kinds have a CIS check | The benchmark itself has none for them |
| 3 | A build project or a function that shall run inside the network is built outside it | An example for each that lives in a network |
| 4 | Bot names, account numbers of partners and the like have to come from the person. Pulli lists them as "to replace" | Nothing planned |
| 5 | A stack with modules or files with values is checked but not repaired, and modules from a registry block the gate | Repairs that check every stack that uses the module, and a way to pin such modules |

## Version 0.9.0, 30 December 2026

The three weak points of the first benchmark, on 74 prompts that were already known and 20 new public ones that were set aside for this. The numbers are in the [benchmark](../benchmark/README.md), the decisions in [0019](decisions/0019-beyond.md). On 50 more public prompts, which nobody read before the end, 35 % of the runs pass, against 5 % for the model alone. Numbers 5 to 7 of the open list come from reading what failed there.

### Found and fixed

| # | What was wrong | How it was seen | What changed |
|---|---|---|---|
| 1 | Pulli built ten kinds of resources. The rest of a request was named and left out | The first benchmark | What else was asked for is added once the line is closed, one or more resources at a time |
| 2 | Asked what a request names, the 7B model also listed what it only mentions. A group that "may look at EC2 instances" got a server | 45 of its answers, read one by one | A type counts only when the request says its telling words, and when the thing is built and not just used |
| 3 | "Auditors in account 345678901234 may read everything" became a role for a server that writes to a bucket called releases. Every check held | Reading the code of a run that had failed its need | Accounts, open ports and "read everything" come from the words of the request, by code |
| 4 | The repairs by the model added next to nothing, and a wrong block often came back wrong three times | The first benchmark | Pulli puts its own tested block back. The model repairs only what is not Pulli's |
| 5 | "Create the bucket, plus a role" built the role alone, because "the bucket" sounded like one that exists | A miss of the first benchmark | A bucket that is to be created counts as new |
| 6 | "A custom parameter group" became a group of people | A public prompt about a database | Ten kinds of groups are no longer taken for people |
| 7 | The page said that a part was left out although it stood in the stack under another name | Comparing the list with the code | The list is held against the finished code |
| 8 | A closed line said nothing about added parts that no check looks at | Reading a finished run as a stranger | The Studio, the terminal and the report name them |
| 9 | A fault inside the runner left a run waiting for ever | A test that hung | The run stops and says what happened |
| 10 | Every stack with a module blocked the gate | Phase 6 | Modules of the same repository are read as part of the stack that uses them |
| 11 | A closed stack held `arn:aws:iam::123456789012:role/...`, an account nobody has | Reading a delivery stream that passed its judge | Values that the request did not give are listed as "to replace" |
| 12 | Many additions failed because they pointed to a bucket or a network that was not there | The reasons of 40 rejected rounds | What an addition points to is added too, from a tested file, or joined to what the stack has |
| 13 | A tested example with a longer name did not plan: a load balancer may only have a prefix of six characters, and a database name no dash | Giving every example a name of two words in the test | Both are cut to what AWS takes, and the test keeps the longer names |
| 14 | When a tested example took over, a detail that only the model had written went missing in silence | A build project "with secondary sources" | Such a detail is named as left out |
| 15 | A request for a load balancer alone stopped Pulli with an error, because its network needs no model and the count of the model's work was empty | The first start of the second measurement. Two of 24 parts stopped, and the prompts were not read | A draft may consist of tested files only |

### Still open

| # | Weakness | Plan |
|---|---|---|
| 1 | An addition is made of what the 7B model knows. Rare services often come out wrong, and are then left out by name | A larger model, which can be set today |
| 2 | Few of the added kinds have a CIS check | The benchmark itself has none for them |
| 3 | A stack with modules or files with values is checked but not repaired | Repairs that check every stack that uses the module |
| 4 | Modules from a registry block the gate | A way to pin and store them |
| 5 | One network for each stack. Two networks with a connection between them, or a NAT gateway on its own, came out wrong in 14 of 15 runs | Tested files for both |
| 6 | A rare service is sometimes read as its better-known relative, such as an Aurora cluster as a plain database | A larger model, or more tested files |
| 7 | An added function gets no right to read the bucket beside it. The page names that as left out | A tested file for each pair that people ask for often |

## The first installation outside the workspace, 30 December 2026

Venkatesan installed Pulli on a Windows laptop, with sign-in through GitHub.

| # | What was wrong | How it was seen | What changed |
|---|---|---|---|
| 1 | A new installation turned its own owner away with "Ask an Owner to add your GitHub name". There was no Owner yet | The first sign-in | It says that there is no Owner, and which line makes one. The guide says that nobody gets in without that line |
| 2 | "New request" and "Search" broke into two lines at the width of a laptop, next to a GitHub name of twelve letters | The first page after signing in | The bar goes by its own width. A test holds it at ten widths with the longest name |
| 3 | The Studio, the page for submitted code and the controls scrolled sideways on phones narrower than 368 pixels | Measuring the bar at every width | Choice lists shrink with the page. The same test holds it |

The finished version 0.8.2 was then tried from a fresh public clone, after an update from 0.7.0, with the real model:

| # | What was wrong | How it was seen | What changed |
|---|---|---|---|
| 4 | A library reported its use to Microsoft: ONNX Runtime, which has this switched on in its releases. `docs/data.md` said that nothing leaves the computer | A warning about "telemetry" on the command line | It is switched off in the images and in the code. A test holds it |
| 5 | `pulli fix` with the command from the guide for Linux ended with "Read-only file system" | Following the guide word for word | The model of the search is found by every user. CI runs that command |
| 6 | Without `--user`, `pulli fix` worked for three minutes and then could not write the file | The same | It looks first |
| 7 | A check on GitHub failed now and then, because two tests fetched the model of the search into the same folder at once | The pull request for the rows above | It is fetched once, before the tests |
| 8 | The update to 0.8.3 ended with "Could not find a version that satisfies the requirement uv". One download had stalled, and pip gives up without another try when an answer stops halfway | Venkatesan's laptop, on a home connection | Every download in the images tries again or goes on where it stopped. Over a connection that dropped 20 downloads and stalled 4, everything was built in three minutes. The build before ended at the first one |

## Phase 8, 30 December 2026

The first page was read as a stranger, the demo ran behind HTTPS with its own certificate, a visitor used up their runs, and a year of AWS bulletins was held against the rules of Live.

### Found and fixed

| # | What was wrong | How it was seen | What changed |
|---|---|---|---|
| 1 | Nothing told a visitor that their words go to a company that hosts the model | Reading the demo's own page against the Studio | The host stands next to the field, on both pages that take text |
| 2 | Each page showed a visitor the full number of runs, however many were used. The server that draws the page asked for itself, not for the visitor | Starting a run and opening the Studio again | It passes the address of the visitor on |
| 3 | A hosted model that was busy for a moment ended the run | Reading the limits of the free plan: 8,000 tokens a minute | Pulli waits as long as the host asks for, up to two minutes, then stops with a reason, and the run can go on later |
| 4 | The first page showed an empty code window for seconds, because the model had read for minutes before its first word | The first version of the page, as a stranger | The clock of the picture starts again at the first word |
| 5 | The page for submitted code let a visitor paste a stack and press the button, although no run was left | Writing the test for it | It says so first, and leads to the recorded runs |
| 6 | Behind a proxy all visitors shared one address, so three runs would have been the whole day for everybody. The limit for sign-ins from phase 7 had the same fault. The web container does not add itself to the list of addresses, and we had counted it | The journey of a visitor, and a server that writes down what it is asked | The address is the last one in the list. Two visitors from two addresses were counted apart behind the real proxy |
| 7 | With motion switched off the picture sometimes stopped one step before the end | The same journeys | Time cannot run backwards between two frames |
| 8 | The proxy could not start, because its settings could not be written into a container that is read-only | The first start of the demo | They are a file in the repository |
| 9 | A run's page moved while it loaded on a slow phone, three times as much as we allow, since buttons and a section were added below the code in phases 5 and 7. The first page moved once | `pnpm speed`, which nobody had run after phase 3 | Room is kept for what arrives later |
| 10 | Three bulletins about RDS and IAM would have been missed, because their titles leave "Amazon" and "AWS" out | A year of bulletins | The rules know both ways to write them |
| 11 | The viewer for traces came from a line of Jaeger that ended a year ago, with 24 critical holes | The first scan of other people's images | Jaeger 2, tried with the traces of a run |

### Still open

| # | Weakness | Plan |
|---|---|---|
| 1 | The demo has run behind HTTPS in the workspace only, and has not met the hosted model from there, because a key belongs to Venkatesan | It needs a server and a key, which are theirs to choose |
| 2 | Somebody with many addresses can take all live runs of a day | Nothing planned. The cost has a limit, and the recorded runs stay |
| 3 | "A network for a three-tier application in Singapore, with separate subnets for web, app and database" gets one public and two private subnets that are not named after the tiers, and the page does not say so. It was recorded for the first page and left out for this reason | With the other parts that people ask for, under phase 4 |
| 4 | The newest image of Caddy, which faces the internet in a demo, is built with a Go that has four known ways to waste its time or memory. None of them lets anybody in. Its zlib has a critical hole that is repaired elsewhere | It has 128 MB and starts again by itself. Take the next image. The scan in CI names what it closes |
| 5 | The newest image of Postgres still carries 4 critical holes that are repaired elsewhere: three in the Go of its small start helper, one in Kerberos | Only the other containers can reach the database. Take the next image |
| 6 | Nobody outside the project has read the first page | Ask the first visitors. The feedback list is only for people with an account |

## Phase 7, 30 December 2026

Pulli ran as a deployed copy beside the one for development. Workers were killed, the model and the sandbox were switched off, a table was dropped, and somebody new started from the repository.

### Found and fixed

| # | What was wrong | How it was seen | What changed |
|---|---|---|---|
| 1 | The settings of a deployed copy never reached its containers. They read the settings of the repository instead | The first deploy to staging, on the wrong port | Each place names its own file |
| 2 | Traces and metrics were not started in a deployed copy, and nothing said so | Looking for Prometheus in staging | A deploy starts what its settings ask for |
| 3 | The service that sends alerts could not start, because its folder was read-only. A new address for alerts was ignored until the next restart by hand | The first alert that never arrived | It starts, and a new address takes effect with the next deploy |
| 4 | The runbook for a missing model named a setting that does not exist | Following the runbook | It names the right one |
| 5 | The command for a new developer ended with an error, although Pulli ran | Starting from a fresh clone by the page | It ends without one |
| 6 | A server that downloads and runs a script when it starts looked like any other. The first note about it stood in a closed list | The threat model, then the page read as an engineer | The page, the command line and the comment name each script. On the page it stands next to the headline. Pulli writes none itself |
| 7 | An older version refused fields that a newer one had stored, so going back would have stopped Pulli | Planning the rollback | An older version ignores them, and a rehearsal goes back in 13 seconds |
| 8 | One repair used an example address, and only the command line said so | Left open in phase 6 | The page says it too |
| 9 | One visitor could keep the API busy alone, because only new runs were limited | Writing the threat model | 600 requests a minute for each person or address |
| 10 | Somebody asked for a server that installs nginx when it starts. The page called the server "Runs nginx web server" and did not say that nothing installs it | A request that the model had not seen, read as an engineer | The page lists the script as left out |
| 11 | On GitHub all journeys passed and the job was stopped all the same, at its limit of 35 minutes | The pull request of the benchmark | Desktop and phone run side by side |
| 12 | The image for backups held a critical hole and four high ones that its publisher had not repaired yet | The scan on GitHub | It stands on another base, which has none |

### Still open

| # | Weakness | Plan |
|---|---|---|
| 1 | The webhook has only met a stand-in for GitHub. Sign-in met GitHub itself on 30 December 2026, on Venkatesan's laptop | The first Pulli with an address on the internet |
| 2 | Nobody has applied the Terraform for an own server, because it costs money every month | The public demo needs a much smaller server, see `docs/demo.md`. This one is for a team with its own model |
| 3 | The API is one process. It is full at about 100 answers a second, and its limits live in its memory | More processes when one is not enough. The limits would have to move to the database |
| 4 | With the local model, one run at a time takes minutes. The model is the first thing to break when several people write | A hosted model, or a computer with a graphics card |
| 5 | Releases are signed since 0.8.1, but a deploy does not check the signature | A deploy names each image by its digest. Checking needs the `gh` tool on the server |
| 6 | A start-up script is named, not checked | Nothing planned |
| 7 | Backups lie on the same computer unless somebody names another folder | The Terraform for a server copies them to a bucket every hour |
| 8 | The database, Ollama and the tools for traces and alerts run in images of other people. They are pinned, but no job scans them | Done in phase 8: CI lists their holes with every pull request. Only their publishers can close them |

## Phase 6, 30 December 2026

Pulli checked and repaired stacks that people wrote for IaC-Eval, its action blocked and passed a real pull request on GitHub, and the comment, the PDF and the pages were read as an engineer.

### Found and fixed

| # | What was wrong | How it was seen | What changed |
|---|---|---|---|
| 1 | A repair closed the line and also gave somebody's network another address range and took its IPv6 away. On a real account that deletes the network | The first stack that a person wrote, repaired by the real model, read line by line | In code that Pulli did not write, a block changes only when an open check points to it, and in it only the setting in question. The rest of the answer is thrown away. The merge was tried on 2,713 blocks |
| 2 | A bucket that receives access logs could never be closed by a repair. It needs AES256, and the prompt showed a KMS key | Measuring repairs of foreign stacks | The prompt shows the example that fits such a bucket |
| 3 | A pull request that changes the workflow could also change what the check says about that | Reading the gate as an attacker | The workflow that comments asks GitHub for the changed files itself, and puts the warning first |
| 4 | A `.env` file in a checked folder would have been read as Pulli's own settings | The same | Settings come only from Pulli's own folder |
| 5 | The seal was invisible in the PDF, because the picture had no height | Looking at the first PDF | It has one |
| 6 | A path with a space made the SARIF file point nowhere | Reading the format against the code | Paths are encoded |
| 7 | The report of an old run would have ended in an error once a check is renamed | Reading the export code | The page says why and offers everything as a ZIP |
| 8 | An assistant that asked for a wrong folder heard "Error executing tool check" and no reason | Using the MCP server from a real client | It hears the reason and what to do |
| 9 | The results for `main` never reached GitHub's Security page, because the second workflow skipped pushes. A pull request had nothing to be compared with | Reading both workflows beside the code that they call | It answers a push too, and a test compares the workflows in the docs with the ones that are used |
| 10 | GitHub refuses a whole SARIF file when one result names no file. A stack that Pulli cannot read made such a result | Reading the last part of the diff before the merge | Each result names a file. Without a better one it is the first of the stack |
| 11 | A folder that holds only modules stopped the whole gate, and no other stack got an answer either | Trying the gate on refused folders | The folder is answered like every other that Pulli cannot check |
| 12 | The headline said "1 of 6 checks is open" and left out nine folders that could not be checked. Nothing said how to leave a folder out | Twelve odd folders in one run | The headline counts them, and the comment shows the line for `.pulli.yaml` |
| 13 | Every answer on the command line ended with 19 lines about AI controls that Pulli does not check yet | Reading the answers one after another | One line with the number. The report still names them |
| 14 | A firewall rule that stands beside its group could not be repaired. The model wrote new rules into the group instead, one of them open to everyone, and that was accepted as a repair | The first real pull request in `pulli-gate` | The repair works on the rule at fault, with a tested example, and may no longer touch the group. The same pull request closed in one round, with one changed line in the rule |
| 15 | A repair put the example address 203.0.113.0/24 into somebody's rule and said nothing about it | Reading that repair | The answer says that nobody has this address, and what to put there |
| 16 | The public copy of the gate would have held the code and the prompts that write Terraform | Reading the copy before it left the workspace | They load only when something is written, and the script leaves them out |
| 17 | With Docker off, the answer showed Docker's own error and ended in "running?. Check" | Checking the sample stack after a restart | It says that Docker is not answering. A missing sandbox image has a sentence of its own |

### Still open

| # | Weakness | Plan |
|---|---|---|
| 1 | Pulli refuses modules, `.tf.json` and files with values, and the gate blocks them. Many real repositories use modules | Modules inside the same repository, `terraform.tfvars` and `*.auto.tfvars` are read since 0.9.0. `.tf.json` and modules from elsewhere still block |
| 2 | A pull request can change the workflow that checks it. The comment warns, and only a required owner for `.github` stops it | GitHub's rules for required workflows need a paid plan |
| 3 | On the free plan a private repository cannot block a merge | Nothing planned. The check fails visibly |
| 4 | A stack with a password in the code shows only that. The other checks come after the password is gone | Nothing planned |
| 5 | A network that gets its rules at the edge from a repair lets in only port 443 and answers. Somebody who serves port 80 there has to add it | The change is shown with `--show` before it is written |
| 6 | On the page, a repair does not yet say that an address is only an example. The command line and the MCP server do | Fixed in phase 7 |

## Phase 5, 30 December 2026

Pulli ran with real news, two emulators and two real versions of its tools, and the new pages were read at 390 and 1440 pixels.

### Found and fixed

| # | What was wrong | How it was seen | What changed |
|---|---|---|---|
| 1 | A stack that was safe in the code opened as soon as it was deployed: a private server looked reachable, and a network endpoint "let everyone in" | Deploying every kind of stack to the emulator | AWS and the emulator fill in values that the code does not name. They no longer count as the owner's choice |
| 2 | One look at the emulator took 10 to 14 seconds, too slow to notice a change within 30 | Timing the parts of a look | The AWS provider and Checkov stay warm. A look takes 1 to 3 seconds |
| 3 | On a phone, a changed bucket policy pushed the page 44 pixels to the side | The browser journey on the phone | Long names and values break |
| 4 | Choosing a piece of news marked the stacks, and no line was drawn to them | A screenshot | The line is drawn after the page is in place, and a journey counts the lines |
| 5 | A second Pulli on the same computer ended the watches of the first | A test that lost its emulator while the app ran beside it | Only rooms older than any watch are cleaned up |
| 6 | One public bucket was reported as two changes, with the whole policy twice | Reading the notice as an engineer | The copy is left out, and only the lines that differ are shown |
| 7 | The emulator went on being asked while nobody looked at the page | Leaving the tab open in the background | A hidden page stops the looks, and a watch without a visitor ends after five minutes |
| 8 | With no internet, five sources said the same thing in five paragraphs, in the colour of an open check | Starting Pulli without a network | One sentence, in the colour of text |
| 9 | A LocalStack without a token ended in "No such container" | Starting it without one | The page says that the token may be missing or wrong |

### Still open

| # | Weakness | Plan |
|---|---|---|
| 1 | A bulletin is matched by the service in its title. In the 26 bulletins of December 2026 that was right: the two that name S3 only in their text are about other products. A longer time has not been tried | Done in phase 8 with 384 titles, in `docs/decisions/0017-demo.md`. Three more match now |
| 2 | The current LocalStack has not been tried, because it needs a token | When somebody has one |
| 3 | The watch sees changes to the parts of the stack. A new bucket that somebody makes beside it is not in the stack, so nobody sees it | Say so in the write-up. A real account needs a tool that looks at the whole account |
| 4 | Neither emulator decides who may open a file, so an open policy is read and not tried out. The page says so | Nothing planned |
| 5 | A rule that deletes files keeps a deploy waiting for about a minute, because the AWS provider waits | Take a provider that does not |

## Phase 4, 29 December 2026

The benchmark asked the same model 70 requests in four ways. Only the answers to the 30 open ones were read to improve Pulli.

### Found and fixed

| # | What was wrong | How it was seen | What changed |
|---|---|---|---|
| 1 | Pulli passed over a detail in 8 of 30 requests and then said that nothing was missing: two servers became one, and a key's alias, a move to Glacier, two public subnets, a network without the internet, a read replica and the address range of an office were lost | Holding each open request against its plan | Counts, names and periods come from the words of the request, five of these are built, and the page lists the others as left out |
| 2 | A key for our account and one other was written wrong. The repair took the other account out, and nothing noticed | Reading the answer to the repair | The account is a job of the key, proven in every round |
| 3 | "A developers group that can read and write in the bucket" became a bucket without a group, in three of three runs | The first drafts of the open requests | A group or role that the model overlooks is built all the same. The bucket belongs to somebody already and is not built again |
| 4 | An error that shows only once values are known ended the run as a fault of the tools | The first pass | It counts as a fault of the code, and the repair gets it |
| 5 | Good code with `random_pet` or `random_shuffle` failed, because the stand-in values had underscores and empty lists | The same | Stand-in values have the form of real ones |
| 6 | A strict hosted model refused every request, because the form did not forbid extra fields | The first call to Groq | The form says so |
| 7 | An encrypted audit trail got a second key that nothing used, and every key was described as "Encrypts the signing data" | Reading the drafts as an engineer | The trail has its own key, and the description names what the key is for |
| 8 | A model took "CloudTrail that records every read and write" for two buckets, and no trail was built | The first drafts of the second model | A trail that the request names is built, or listed as left out |
| 9 | A pasted file that uses one name for a setting and for a block below it crashed the run, again and again | An answer of the second model that got twice the room | The file is refused with the reason, with a test |
| 10 | With one more entry the menu was one pixel wider than a phone, and "Left out" broke into two lines | Screenshots at 390 pixels | Both fit |

### Still open

| # | Weakness | Plan |
|---|---|---|
| 1 | On prompts that other people wrote, Pulli holds everything asked for less often than the same model alone. It builds ten kinds of resources and leaves the rest out | The most useful next step after phase 8. The runs on the page show which parts people miss |
| 2 | The repairs hardly ever run with the two small models, and 47 of 71 did not plan. They pay off with code that Pulli did not write | Measured in phase 6: 54 of 56 open checks in 16 stacks closed, and 55 after one fix |
| 3 | A read replica, the users of a group, a NAT gateway, object lock, CloudWatch Logs for a trail and a firewall for one address range are left out, and the page says so | With number 1 |
| 4 | Sizes, such as 100 GB of disk or 14 days of backups, are written by the model and not proven | With number 1 |
| 5 | The held-out prompts have been read now. The next benchmark that follows changes to Pulli needs new ones | Before Pulli is changed because of these results |
| 6 | One run takes three minutes of model time on four cores, three times as long as the model alone | A hosted model needs a second and passes as many prompts. It can be set, and requests then leave the computer |
| 7 | The hosted model got each of 20 prompts once, because the free plan allows 100 answers a day | More repeats, if a decision ever depends on it |

## Phase 3, 29 December 2026

Pulli got Terraform that it had not written, and the pages were read at 390, 820 and 1440 pixels in both themes.

### Found and fixed

| # | What was wrong | How it was seen | What changed |
|---|---|---|---|
| 1 | The repair of submitted code lost the firewall and the user name of a database. The model had copied the example instead of the user's block | The first real run with somebody's own file. The rule rejected it three times | The model gets the user's own block with the wrong settings corrected |
| 2 | A safe bucket made with `for_each` stayed open for ever | A real run with two files and loops, 8 of 10 checks closed. Then the same code in the sandbox without a model | Pulli's own rule replaces that Checkov check, and every control is tested on stacks with `count` and `for_each` |
| 3 | Examples for a resource in a loop left out the loop, and the model deleted half of the buckets | The same run | Examples follow the names and the loop of the user's code |
| 4 | A page could show what the server had read for an earlier visitor. The browser then threw the page away and drew it again | An error in the browser console on the phone | Every page the server draws has its own memory |
| 5 | The text moved while the fonts loaded, and dates came in late | The speed test on a slow phone | Stand-in fonts with the same width, and dates come with the page |
| 6 | Choosing the map from the menu held the page for 288 ms | The same test | The menu closes first, then the map is prepared. Choosing it now takes 56 to 128 ms |
| 7 | The main button could not be read on the border in the light theme | A screenshot | The button takes the colours of the surface it is on |
| 8 | A run of submitted code was called `aws_s3_bucket.invoices, aws_s3_bucket_versioning.invoices and 2 more`, and broke in the middle of a word | Screenshots of the list on a phone | It is called "Submitted code: invoices bucket and orders database" |
| 9 | "A public web server that keeps customer uploads in a private bucket" led to the question whether the files are public | A real run | A request that calls its files private is not asked |
| 10 | Every check held, and nothing said that the firewall of a database still let the whole internet in. No CIS control covers that port | Reading the repaired example as an engineer | The map names a firewall that is open to everyone, also when nothing leads there |
| 11 | A server got no rights on a bucket in its stack, and every server reached every database | Open since phase 2 | Both are facts on the page that can be changed, proven for each server |
| 12 | A request for AES256 was overruled without a word | Open since phase 2 | The page lists it as left out: "AES256 instead of a KMS key" |
| 13 | A file of 150 KB with one very long word kept the server busy for minutes, and nobody else got an answer. Deep nesting ended in an error without a reason | Sending files made to waste time, on the last read of the code | Sixteen such files are read in under two seconds each. Code nested too deeply is refused with that reason |
| 14 | A `providers.tf` of the user lost everything but its settings in the download | The last read of the code | Its other blocks come after the settings, with a test |
| 15 | The secret part of a share link was written to the server's own log | The last read of the code | The log says that a shared run was opened, and not which link |
| 16 | Typing fast in the search and pressing Enter opened the first entry of the old list | A browser journey that failed on a fast computer | The list follows every key at once. Only the search on the server waits |
| 17 | The map said that no way leads to a bucket, although the server had the ready-made AWS policy for all of S3, or a right with a condition. It also said so with a load balancer in the stack, which Pulli does not follow | Reading the rules behind the map, then a stack with both in real Terraform | The map shows every right that could be used. When a service is in the stack that Pulli cannot follow, it says so instead of promising |

### Still open

| # | Weakness | Plan |
|---|---|---|
| 1 | Nobody has reviewed the control mappings. The page says so beside each check | Venkatesan and Neethivendhan |
| 2 | Whoever can open Pulli can open every run. Links for reading only matter once there are accounts | Fixed in phase 7 |
| 3 | Modules, `.tfvars` files and a second AWS provider are refused with a reason | Modules in the same repository and the files with values that Terraform reads by itself are checked since 0.9.0. A second AWS provider is still refused |
| 4 | A stack of five parts takes nine minutes on a computer without a graphics card, and the repair of a small file three | Phase 4 measures it, also with a hosted model |
| 5 | The start-up script of a server is not read | Named since phase 7, still not checked |
| 6 | The speed numbers come from the workspace with a slowed connection and processor, not from a real phone | When the demo has a public address |
| 7 | Terraform, its providers and Conftest are built with an older Go that has known holes. No newer releases exist yet. The sandbox has no network | Take new releases when they come |

## Phase 2, 29 December 2026

Pulli ran on requests that the model had not seen, and its Terraform was read line by line.

### Found and fixed

| # | What was wrong | How it was seen | What changed |
|---|---|---|---|
| 1 | A group got rights on a bucket name that does not exist. Every check held, and the group could have read nothing | A real run: a bucket for sales reports and a group that reads it | Rights must point at a bucket of the stack or at one the request names, and also at its key. The model sees the right address in its example |
| 2 | For a server with a database, the model wrote the server and forgot its firewall, its role and most of the network. Two repairs did not bring them back | The first real run beyond storage | The model gets one whole tested file for each part and returns it whole. A network that nobody asked for comes from Pulli |
| 3 | The model changed finished files: it let in an invented account, and wrote a key policy open to everyone | Real runs for logs, invoices and contracts. The checks caught all of them | It sees the numbers of the controls and not their texts, which read like orders |
| 4 | Two servers that "share a folder" got no folder, and nothing said so | A real run | More words count, and the page names whatever was left out |
| 5 | A bucket that the request only mentions was built again | A real run: a role for an existing bucket | A bucket that belongs to somebody already is not built. The page says that it is not part of the stack |
| 6 | A private server could still be reached through a second network card, an extra firewall or a default public address | Reading the check against the ways into a server | Each of them now opens the line, with tests |
| 7 | A condition that matches everybody counted as a limit, and a role could be used by every GitHub user | Writing policies as an attacker would | Wildcards and variables no longer count, and an open sign-in provider is a stranger |
| 8 | Any comment in Terraform was refused as a hidden block, since phase 1 | A property test with ordinary comments | Comments are allowed. Orders to a checker are still refused |
| 9 | A script or a failed test that had drawn a seal never returned. The worker was not affected: it stops in under a second | A small script that did not return, and then timing the worker | The drawing engine is closed when the process ends, with a test |
| 10 | Code that needs too much memory looked like a fault in Docker | A plan with a very large count | The run names the cause, and the model gets it as a problem to fix |
| 11 | A setting that the stack has, encryption, was listed as left out, and a closed line said that nothing was missing beside a list of what was left out | Looking at the screenshots of a finished run | Words that belong to a part do not count, and the sentence points at the list |
| 12 | A database asked for "in one zone and easy to delete" got two zones and deletion protection, and the page did not say so | A real run for a cheap test database | The page names a wish that the checks forbid as left out: one zone, easy deletion, no encryption |

### Still open

| # | Weakness | Plan |
|---|---|---|
| 1 | A server gets no rights on a bucket in the same stack. The page says so, but many requests need it | Fixed in phase 3 |
| 2 | Nobody has reviewed the control mappings. The page says so beside each check | Venkatesan and Neethivendhan |
| 3 | Every server in a stack may reach every database and folder in it | Fixed in phase 3 |
| 4 | When a request asks for AES256 instead of a managed key, the repair undoes it. The page shows the open check and its repair, but does not say that the request was overruled | Fixed in phase 3 |
| 5 | A stack of five parts takes nine minutes on a computer without a graphics card | Phase 4 measures it, also with a hosted model |
| 6 | The start-up script of a server is not read | Named since phase 7, still not checked |
| 7 | Terraform, its providers and Conftest are built with an older Go that has known holes. No newer releases exist yet. The sandbox has no network | Take new releases when they come |

## Phase 1, 29 December 2026

### Found and fixed

| # | What was wrong | How it was seen | What changed |
|---|---|---|---|
| 1 | The model wrote an encryption key whose policy let anyone on AWS manage it, and no control looked at key policies | A real run for a contracts bucket | A new check on the policy of the key a bucket uses, with three fixtures. The control text now says that a key needs no policy of its own |
| 2 | After an invalid draft, the model repeated the same mistake and rewrote the rest of the stack from memory | The same run, round 1 | The repair now shows only the broken blocks, with a pattern that is known to work |
| 3 | A stack without something the user asked for was labelled "all hold" | Reading the page code against the event log | The page lists what is missing, and the tab says how much |
| 4 | "You did not say how long to keep files", although the request said that nothing is ever deleted | The same run | Requests that say files must stay are recognised |
| 5 | A failing check showed only its ID | Using the evidence list as an engineer | Each failing check says what it found |
| 6 | The model step showed only a counter for minutes | Waiting for real runs | After 20 seconds the page says why it can take minutes |
| 7 | The live page did not come back after the API had stopped | Stopping the API during a run | It connects again and continues from the last event |
| 8 | A closed line said that the stack may pass the gate, and there is no gate yet | Reading the page as a panel member | It says what is proven instead |
| 9 | The web image held npm, with 17 serious known holes, and Pulli never uses it | The image scan in CI | npm is not in the image any more |
| 10 | A policy, key, versioning or deletion rule written inside the bucket block was not seen. A public policy there passed, and versioning there was called missing | Opening an earlier draft, and then reading the rules for what they skip | The rules and the job checks read both places, with three new fixtures that must fail |
| 11 | An earlier draft with open checks said that every check holds, because the sentence described the whole run | Opening the first draft of a closed run | The sentence describes the draft on screen |
| 12 | A request to keep old versions and delete everything after a year closed, although the old versions would have stayed for ever | A run with a request the model had not seen, and then reading its Terraform | Such a bucket must also delete old versions, the job check proves it, and the page says how long they are kept |

### Still open

| # | Weakness | Plan |
|---|---|---|
| 1 | Nobody has reviewed the control mappings. The page says so beside each check | Venkatesan and Neethivendhan |
| 2 | With benchmark v5.0.0 no control covers public principals, so an open key policy shows up only as advice | Fixed in phase 2 |
| 3 | A request that names who may read the files, such as another account, is not tracked as a requirement | Fixed in phase 2 |
| 4 | A bucket that receives S3 access logs cannot use a KMS key as its default, and Pulli does not ask about that | Fixed in phase 2 |
| 5 | A fault in our own tools during validation is reported as a fault in the code | Fixed in phase 2 |
| 6 | Terraform, its providers and Conftest are built with an older Go that has known holes. No newer releases exist yet. The sandbox has no network | Take new releases when they come |
| 7 | A bucket can use a key from outside the stack. Pulli cannot read the policy of that key, and does not say so | Fixed in phase 2 |
| 8 | The grain on the line is an SVG filter, not the WebGL layer from the spec | Done in phase 8, on the first page and in the moment the line closes |
