# 0004: How the pipeline works

Date: 29 December 2026. Status: accepted.

| Decision | Reason | What would change it |
|---|---|---|
| The run's event log is the only state. Each step reads the state folded from the log, and the next step is a pure function of it | A run that stops anywhere continues without repeating a finished stage. A test stops a run at 13 different points and checks this | Nothing planned |
| LangGraph moves between steps, but keeps no checkpoints of its own | Two stores of the same truth can disagree | A step that needs state the log should not hold |
| Validation and checking are two sandbox runs | A saved plan can be checked again when a policy or Checkov changes, without planning again. The second run takes 4 s | Nothing planned |
| Files go in and results come out through standard input and output | The worker can then run in a container, where a folder on the host cannot be mounted | Nothing planned |
| A repair returns only the blocks it changes, and Pulli puts them back by address | The model cannot drop a resource by forgetting it, and the prompt stays short | A model that edits files reliably |
| Pulli writes the provider settings itself | The region is part of the spec, so the model has nothing to decide there | Stacks with several regions |
| Whether an invalid draft lost a resource is judged from its text | There is no plan to compare with | Nothing planned |
| A check that held and now gives no result counts as lost, if its resource is still there | Otherwise hiding a check would look like progress | Nothing planned |
| The embedding model is `sentence-transformers/all-MiniLM-L6-v2`, run with ONNX Runtime through ChromaDB | The `sentence-transformers` package needs PyTorch, which adds gigabytes to the image for the same vectors | A model that has no ONNX version |
| Python draws the seal by running `kolam.js` in an embedded V8 | The generator is used exactly as written, so the seal in a bundle matches the one on screen | Nothing planned |
| Tests replay stored model answers, found by a hash of the prompt | A changed prompt fails until its answer is recorded again, so a stored answer can never hide a prompt change | Nothing planned |

## What a request can turn into

The model fills in a form. Plain code then decides what the form means:

- The region comes only from words in the request.
- A job, such as keeping old versions, counts only when the request has words for it.
- Whatever was not said becomes an assumption that the user can change.
- One question is asked: whether people on the internet should read the files. It is the only answer that changes the design of an S3 stack.
- A request that also needs other services stops with a plain message.

## Encryption

Control 3.1.5 in v7.1.0 leaves the choice of key to the data's classification. Pulli asks for KMS encryption on every bucket, and for a key of its own when the data is confidential. This is our reading, and nobody has reviewed it yet.
