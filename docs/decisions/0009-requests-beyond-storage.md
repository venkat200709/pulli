# 0009: Requests beyond storage

Date: 29 December 2026. Status: accepted.

A request may ask for buckets, servers, databases, networks, shared folders, audit trails, keys, roles, groups and password rules. Anything else stops with a plain message.

| Decision | Reason | What would change it |
|---|---|---|
| A stack is a list of parts, and each kind of part has its own fields and jobs in `intent.py` | One flat form would let a database expire after 90 days. Old runs still read, because a bucket kept its shape | Nothing planned |
| `controls/patterns/<type>/` holds one secure example for each kind, and one file for each job. The addresses in them decide the dots before any code exists | One source for what a part needs, what the model sees and what gets checked. A test plans complete stacks of these examples and every dot must hold | Nothing planned |
| The model writes one part at a time, and code keeps each block with the part that owns it | A 7B model repeats or forgets things in a long answer. A block that belongs to another part is dropped, so nothing is declared twice | A larger default model, if the benchmark shows that one answer is as good |
| The model gets one tested file for the part, with a numbered list of its blocks, and returns the whole file. It sees only the numbers of the controls that the file already meets | With several short examples the 7B model wrote only the main resource and forgot its firewall and role. The same request went from still open after two repairs to closed on the first draft. With the text of the controls it changed finished files: it let in an account it made up, because a control text mentions known accounts, and it wrote a key policy open to everyone, because a control was called "Name who may use the key" | Nothing planned |
| The model proposes the parts, and plain code keeps a part only when the request has a word for it | The same rule as for buckets. A model that invents a database cannot add one, and the page shows what was assumed | Nothing planned |
| A server is opened to the internet only when the model and the words both say so | Opening is the harmful mistake. A server that stays closed costs one click | Nothing planned |
| A network is added when something needs one, and it is Pulli's own tested network, not the model's | A server without a network lands in the default network of the account, which no check can see. Nobody asked for the network, so there is nothing for a model to decide. Copying 130 lines took it four minutes and it dropped most of them | A request that describes its network. The model writes that one |
| What is not built is named on the page as left out. When it is a known AWS service, the run stops instead | A part that disappears without a word is the worst answer | More kinds of parts |
| A server without visitors gets no address and no way out | Nothing in the request asks for it. The page says so | A request that says what the server must reach |
| What was asked is a job, and jobs are checked on the plan: who reaches the database, on which port, with which engine, whether CloudTrail may write to its bucket and use its key | A dot says that a stack is safe. A job says that it still works | Nothing planned |
| "Keeps everyone out" is a job of every bucket | v5.0.0 has no control for public policies, so only v7.1.0 would have caught one | Nothing planned |
| A role or group in a stack with buckets gets its rights on those buckets, and on their keys. A bucket that nobody named is a loss, and one from outside the stack is listed as not checked | The model gave a group rights on a bucket name that did not exist, every dot held, and the group could have read nothing | Nothing planned |
| A reader from another account needs its 12-digit number | A name cannot be checked. With a number, the bucket and its key must both let that account read, and nobody else | Nothing planned |
| A server in a stack with buckets may read and write their files, and nothing else. The page shows it as a fact that can be changed | Most requests with both mean it, and asking each time would be one question too many. The network gets a private way to S3, so that a server without the internet can use it | Nothing planned |
| With two servers or more, each database and folder lists who reaches it. All of them, until the user takes one off. The job then also checks that the others are kept out | A firewall rule for "the servers" lets in the one that was not meant | Nothing planned |
| A fault in our own tools ends the run with that message | It used up a repair round and told the model to fix code that was fine | Nothing planned |

## Known limits

- One stack holds at most eight parts and uses one network.
- A web server answers on port 443. Pulli does not install a program or a certificate on it.
