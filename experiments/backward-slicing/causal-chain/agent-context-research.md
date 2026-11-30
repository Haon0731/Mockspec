# What a Coding Agent receives from static analysis

MockSpec can give a Coding Agent the original program expressions and a few English labels. Chinese prose is optional. This is a design judgment. The studies below show how to deliver evidence and leave the choice of language for MockSpec open.

## What the published systems pass to the model

| System and task | What reaches the model |
| --- | --- |
| SymPrompt, regression test generation | Each selected path gets a prompt with the method signature, branch conditions and, where available, the return expression. The prompt includes the method under test and selected type and dependency definitions from its file. In the paper's example, `returns: <return_value>` introduces the expression used to guide assertion generation. [Sections 3.3–3.4 and Figure 7](https://arxiv.org/html/2402.00097v1#S3.SS4) |
| AutoCodeRover, repository repair | The model starts with the issue and calls search tools that return class signatures, method bodies or nearby source lines. Each round can use previous results. The patch writer receives the suspected locations and the retrieval history, including calls, results and analysis. [Table 1 and Sections 4.3–4.5](https://arxiv.org/html/2404.05427v1#S4.SS3) |
| Agentless, repository repair | The model first sees the issue and a directory tree. It then sees declarations from selected files, followed by source for selected symbols. The repair prompt includes windows of source around the proposed edit locations. [Sections 2.1–2.2](https://arxiv.org/html/2407.01489v1#S2.SS1) |

## What was tested about language

Afrin et al. varied the language of the task description across 460 code-generation tasks, evenly split between Python and Java. They compared English with four curated translations, including Chinese. Which language performed best depended on the model and programming language. Their outcomes included test pass rates and code quality. The effect of translating a slice hint on the fidelity of a generated mock interaction remains an open question. [Study design and results](https://arxiv.org/html/2607.14816v1#S4.SS1)

## Implication for this experiment

Use the visible assertion as the starting point. For each candidate path, show the relevant guard in its original spelling, the dependency receiver and arguments, the source location, and how the result or exception reaches that assertion. Mark the place where evidence stops with `Unknown` and a short reason. A call observed along a path can guide source inspection. Requiring a mock interaction assertion also needs support from the visible test objective. The existing path format already distinguishes `reads`, `requires` and `on_path`. [Experiment format and scope](README.md)

Short English labels are a practical default for the agent. A Chinese explanation can serve a reviewer who wants one. This literature review leaves the relative performance of these choices on MockSpec unmeasured.
