# 从残缺测试观察追入 CUT

这个独立原型回答“当前断言读了哪次调用的结果，这个结果可能经哪些源码分支产生”。输入是单个审核后的冻结案例。输出供 Coding Agent 阅读，由 Agent 决定如何补全 Mock。切片生成阶段仅解析源码。下方的三例消融单独记录了模型生成和测试执行。

## Agent 交付格式

采用 [SymPrompt §3.4、图 7](https://arxiv.org/html/2402.00097v2#S3.SS4) 的方法签名、路径条件和出口表达式。MockSpec 从已有断言出发，先给出该断言（含期望）和它读取的那次调用；测试侧有守卫时写在观察旁。每条路径用 `conditions` 表达必须同时成立的条件及方向，用 `outcome` 保留返回、抛出、边界异常或状态写入的源码。可选的 `context` 只放有助于理解守卫、出口或路径调用的几行源码。仅知调用在路径上发生时，用 `on path` 标明。

方法签名和测试观察给出逻辑文件路径。路径内的 `L95` 等坐标默认指向方法所在文件；进入其他 CUT 文件时使用完整逻辑路径和行号，同一行有多次调用时加列号。Agent 可以从这些位置继续阅读获准源码。缺失的测试观察或无法绑定的方法、调用用 `null`；仍可交付已知入口、带守卫的调用和局部路径，出口未知时用 `null`。只在 `unknowns` 说明影响观察的断点或截断。与已知输入或观察矛盾的路径排除。

[交付 Schema](causal-chain.schema.json) 使用 `mock-spec.causal-chain/3`，取代此前的逐边设计稿。[Zipkin 消息观察示例](zipkin-message.example.json) 依冻结源码手工整理。运行器默认保存 v1 事实表。给下方任一单例命令加上 `--agent-view`，即可从同一份冻结输入生成 v3 的 `hints.json`。

## v3 三例小试

用同一切片器实际生成的提示如下。每个观察最多保留四条候选路径。测试观察与入口使用完整文件坐标，路径中的 `L行:列` 指向 `method` 所在文件。Spoon 的列号可能同时指向嵌套调用的同一个起始字符，读取时还要核对表达式。

| 冻结案例 | 从产物可以核对什么 |
| --- | --- |
| [Zipkin](evidence/zipkin/hints.json) | 类型观察保留两处抛出点，消息观察只剩第 98 行。第 95、100 行分别读取版本。 |
| [Apollo](evidence/apollo/hints.json) | 两个结果断言都绑定第 80 行调用。第 104 行期望 OK，却仍收到构造 NOT_FOUND 的候选路径。第 106、107 行的反射别名各有一个局部断点。 |
| [Flask](evidence/flask/hints.json) | 第 283 行调用可传播异常。它正常返回时，第 285 行仍可能传播异常。两个消息断言各有自己的测试守卫，外部异常消息的实际来源未确定。 |

`requires` 标出候选路径的分支方向，`may propagate` 表示调用抛出时异常可能到达观察，`on path` 表示这条候选路径经过的调用。是否添加交互断言由 Agent 结合可见目标判断。之前的小试准备了相同残缺测试、CUT 和槽位协议的配对输入。此次对照仅在本地解析源码。

**Apollo 单断言对照。** 在内存中仅把第 104 行的期望从 `HttpStatus.OK` 改为 `HttpStatus.NOT_FOUND`。默认上限四条路径，排序由 `162, 162, 159, 159` 变为 `159, 159, 162, 162`（数字为 CUT 的返回行）。两次均绑定测试第 80 行，保留相同的出口和守卫组合。第 105 行响应体断言和第 106、107 行状态断言各自的完整提示均相同。这个对照检验的是排序对当前断言的响应。第三方 getter 的语义仍是局部未知。

同一观察中的两条路径若出口相同，后续路径用 `shared with path 3, context 1–3` 指向第 3 条路径上下文的第 1 至 3 项，编号从 1 开始。只有连续两项以上的坐标、前缀和表达式全部相同时才折叠，引用总能在同一观察里一次找到原文。每条路径都完整列出守卫和出口。Apollo 的第 3 条路径仍能直接看到灰度分支返回空值，第 4 条路径仍能直接看到缓存读取。按紧凑 UTF-8 JSON 计，Apollo 提示由 24,314 降至 19,882 字节，展开引用后与原提示逐项相同。Zipkin 和 Flask 此轮没有可折叠的片段。

## 三例 Mock 生成消融

从审核输入重建三例，核对全部九个观察与已保存的 v3 提示一致。Apollo 的结果断言绑定测试第 80 行，灰度守卫取决于 CUT 第 179 行的依赖返回值，第 186 行日志只标作路径调用。Zipkin 的消息依赖第 100 行再次读版本，切片在循环上只展开一次，前一节点是否已抛出仍需结合测试中的插入顺序检查。Flask 的第 283 行若正常返回，就继续到第 285 行，两个异常消息的实际来源取决于外部调用行为。

每例各用两个全新 Codex CLI 上下文。两组收到同一残缺测试、同一份 CUT 和相同槽位要求，实验组另收上面的 v3 提示。每组一次生成，六份原始回复均可直接解析注入，生成时无额外工具调用。两组均未收到参考测试或变异材料。评估端核验参考源码和变异补丁身份后，先运行原实现，通过的完整候选再运行该案例的冻结交互变异。参考测试作为执行对照。账户无法访问 Docker，本次使用本机 Java 11 与 Python 3.12、冻结案例依赖。参考测试通过全部原实现，并在全部四个变异上触发预期交互断言。

| 案例 | 两组在原实现上的结果 | 两组检出冻结变异 | 两组匹配的开发者 Verify |
| --- | --- | --- | --- |
| Apollo | 各通过 1 项 | 各 1/1，配置查询由 2 次变为 4 次 | 各 1/1，查询参数和次数相符 |
| Zipkin | 各通过 1 项 | 各 1/1，metadata 获取由 1 次变为 2 次 | 各 2/4，都漏了两个节点各自的版本读取次数 |
| Flask | 各通过 5 项参数场景 | 各 2/2，上下文查询重复，以及回退调用传错状态码 | 各 4/4，覆盖上下文查询和分支内的委托或回退 |

两组在这三个案例中使用的 Mock 和 Stub 都足以满足原测试的可见断言。Zipkin 无提示组额外断言异常路径不会调用 `getKeyspace("zipkin2")`，这条断言与控制流相容，开发者参考没有要求。v3 组省去了它。四个冻结变异都没有单独检验两个节点的版本读取次数，因此两组都能检出全部四个变异，同时仍遗漏参考交互。每例每组只有一份候选，观察到的写法差异仍可能来自采样波动。Verify 匹配采用人工源码对照，只描述参考忠实度。

[六份原始候选、输入摘要和逐变异运行结果](evidence/ablation.json)

**Zipkin 二次版本读取的事后诊断。** 单独把 CUT 第 100 行构造异常消息时的版本读取改为复用第 95 行的局部变量。对原实现和变异各执行四份测试：仅保留普通断言的参考测试两次都通过，完整开发者测试只在变异上失败（要求第二个节点读取两次，实际一次），之前生成的无提示和 v3 候选在两种实现上都通过。因此本次两份候选均漏检这一交互变化。这个诊断衡量重现开发者调用次数要求的能力，单独留证，未计入冻结变异的 4/4。[八次运行的 JUnit 结果和精确改动](evidence/zipkin/reuse-version-diagnostic.json)

**Zipkin 读取关系的单句对照。** 两组各用一个新上下文生成。对照组原样使用上轮 v3 提示，实验组只在第 42 行消息断言的路径旁补一句，指出同一轮迭代中第 95 行的版本读取供第 97 行守卫使用，第 100 行从同一条目再读版本用于消息。两份候选注入后的测试逐字节相同，均验证第一个节点读一次、第二个读两次，均通过原测试并检出复用版本值的诊断变异和原有的重复 metadata 获取变异。相同的对照提示在上轮漏检、本轮检出，每组一次生成不足以估计补充说明对检出率的影响。[两组提示摘要、精确增量、候选及 JUnit 结果](evidence/zipkin/read-relation-pilot.json)

## 三个新案例的配对消融

在生成前固定案例、评分和每组提示摘要。Netty 通过管线分派空闲事件，Druid 根据字节缓冲区中的 ID 查询 schema 并解码，Flask 的上下文决定回调注册或异常。每例取其冻结评估库中的唯一目标变异，三者都重复了一个依赖调用。每组每例独立生成三次，固定模型 `gpt-6.2-sol` 和 medium 推理。两组都收到同一份残缺测试及选定 CUT。成功要求候选通过完整原测试并检出指定变异。[生成前的设计和输入摘要](evidence/heldout-pilot/design.json)

| 案例 | 无切片 | v3 | 评分尺和切片的实际表现 |
| --- | --- | --- | --- |
| Netty 空闲事件 | 3/3 | 3/3 | 删除参考 Verify 后，可见的 `invocationCount` 仍检出重复 increment。两个断言都没有追入事件处理器。 |
| Druid Avro 解码 | 3/3 | 3/3 | 删除参考 Verify 后，重复查询 ID 1234 仍能通过。v3 定位到了 `parse`，遇到 `try` 后四个观察均未给出路径。两组都用 `anyInt()` 配桩，比参考 Stub 宽，但 Verify 都精确检查了 1234。 |
| Flask 回调注册 | 3/3 | 3/3 | 删除参考 Verify 后，重复查询上下文仍能通过。六个观察中四个有候选路径。两组均验证 `get(None)` 一次；每份候选均通过三个参数场景。 |

18 份候选中，每份都恰好匹配本案例的一条参考 Verify，无额外 Verify。每例的三对比较均持平。Netty 和 Druid 各自六份候选逐字相同。Flask 的 Mock 创建方式有差异，实际断言和检出能力一致。两项 Java 切片共六个观察没有输出连通路径，基线也已达到三个重复调用变异的得分上限。结果只覆盖这三个案例和一种变异操作。采用本机 Java 11、Python 3.12 和冻结依赖评估；Druid 缺少的一个 JAR 从另一冻结快照按该案例运行锁中的 SHA-256 核对后使用。[原始候选、v3 提示、校准和逐次运行结果](evidence/heldout-pilot/results.json)

## Druid Java 正常路径修复

[独立的前后对照与复核](evidence/druid-try-normal-path/README.md)。
四个观察均由空路径恢复为两条带守卫的候选。Avro 分支将 registry 返回值经
`rawSchema()` 接到 reader 和解码结果；测试缓冲区的来源和先前调用可定位，
但 `getInt()` 是否读到 1234 仍留作外部状态边界。此修复不更新上面的生成消融。

### Druid 查询参数反事实与三组对照

在内存中仅把 CUT 第 78 行的 `registry.getSchemaById(id)` 改为 `registry.getSchemaById(4321)`。同一测试仍写入 1234。四个观察各有两个候选；八条路径的守卫、出口和返回值到查询调用的联系在两版中一致。原版查询可回溯到第 75 行的 `id = bytes.getInt()` 及测试缓冲区的来源，改后查询不再依赖这次读取。第 75 行仍作为正常完成的路径调用呈现。缓冲区继续参与后续解码，所以整条链仍可显示 `putInt(1234)`，判断实参来源须从查询调用沿依赖边回溯。[逐路径对照及改后提示](evidence/druid-query-argument/counterfactual.json)

下游对照固定为原始案例上无切片、修复前提示、修复后提示各三次；按候选能否通过原测试、Stub 对 ID 的匹配范围以及是否检出冻结的重复查询分别评价。参考测试通过原实现，遇到重复查询报告预期一次、实际两次；只删除 Verify 后原版和变异都通过。9 份候选均通过原测试，并由对 ID 1234 的精确 Verify 检出重复查询（预期一次，实际两次）。先按匿名编号评阅 Stub，再揭晓组别：无切片组 1/3 使用精确 Stub，另外 2/3 用 anyInt()；修复前和修复后两组各 3/3 都用了 anyInt()。四条观察恢复路径后，此例的下游检出与 Stub 精确度未见改善。每组仅三次生成。[原始候选、盲评与逐次 JUnit 结果](evidence/druid-query-argument/results.json) [生成前设计](evidence/druid-query-argument/design.json) · [本地校准](evidence/druid-query-argument/calibration.json)

## 自查与 v3 的四组消融

每个案例在每组独立生成三次，共 36 份。三例均为本轮新案例，Druid 仅保留为先前诊断。四组共用残缺测试、选定 CUT、模型和推理设置。自查要求复核 Stub 的实参匹配范围，以及次数、顺序和禁止调用断言与可见目标的关系。v3 在 MyBatis、Click、Flask 上分别定位 1、1、3 个观察，五个观察均未绑定到产生结果的 CUT 调用。提示只交付观察、部分测试守卫和局部断点。[分组提示摘要、观察和评分项](evidence/self-review-factorial/protocol.json)

| 组别 | 通过原实现 | MyBatis 检出 | Click 检出 | Flask 检出 | 合计检出 | 参考 Verify 关系命中 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 基线 | 9/9 | 3/6 | 9/9 | 9/9 | 21/24 | 27/33 |
| 仅 v3 | 9/9 | 2/6 | 9/9 | 9/9 | 20/24 | 29/33 |
| 仅自查 | 9/9 | 0/6 | 9/9 | 9/9 | 18/24 | 27/33 |
| 自查 + v3 | 9/9 | 0/6 | 8/9 | 9/9 | 17/24 | 25/33 |

每组 24 次检出机会来自相同的 8 个冻结故障各测 3 次。开发者测试通过原实现并检出 8/8，只删除交互断言后检出 0/8。参考 Verify 按语义逐项计数，每轮三例分别有 2、6、3 项。该列衡量与参考交互的一致性，额外断言是否有可见依据需要另行判断。Java 在同包直接执行唯一的 JUnit 测试方法。Flask 参考测试中的绝对源码路径映射到当次运行的原版或变异文件。Click、Flask 分别完整执行六个、五个参数场景。

- MyBatis 的 12 份候选都按列名和类型精确配置 Stub。基线的三份和仅 v3 的两份验证读取恰好一次，能检出重复读取。两组带自查的六份候选全部留下空 Verify。所有候选都遗漏参考测试中禁止额外调用 `wasNull()` 的断言。
- Click 中带自查的六份候选均让构造器返回值依赖本场景实参，另外六份与参考 Stub 一样无条件返回实例。仅自查与基线均检出 9/9。联合组有一份只检查至少一次匹配调用，因而放过重复构造。基线有一份检查对象最终挂到函数上的状态，也检出漏挂，但未检查参考中的 memo 调用次数和实参。
- Flask 四组的 12 份候选逐字相同，均检出全部三类故障。

固定 v3 条件后，加自查的检出数均少 3/24。固定自查条件后，加 v3 的检出数均少 1/24。两因素在这个计数上的差中之差为零。只有三例，每格三份生成，且 v3 没有完整路径，不能据此估计连通因果链的收益。[原始候选、局部评分与逐次执行证据](evidence/self-review-factorial/results.json)

### 重复执行目标调用能否挑出更好的候选

复用上述 36 份补全，每个案例在同一生成组内三选一，共 12 组。先在原实现上运行候选，再在测试副本中重复一次可见的目标调用。MyBatis 重复读取，Click 把原装饰器应用两次，Flask 仅在正常返回分支重复回调。优先选原版通过、重复后断言失败且移除 Verify 后恢复通过的候选，同分取最早生成的一份。选定后按原候选的冻结评分比较。三个插入位置由人工依据测试确定，挑选步骤只读取原实现和候选。相同文本去重后有 15 份，三种运行条件共执行 45 次。

| 挑选方法 | 检出（32 次机会） | 重复调用（8 次） | 其余交互故障（24 次） | 命中参考 Verify 关系（44 项） |
| --- | ---: | ---: | ---: | ---: |
| 固定取第一份 | 25 | 5 | 20 | 36 |
| 组内均匀随机的期望 | 25⅓ | 5⅓ | 20 | 36 |
| 按重复调用探测挑选 | 26 | 6 | 20 | 38 |

Click 联合组的首份候选放过重复构造，探测选到了第二份。若探测分数相同后随机打破平局，检出仍为 26，参考 Verify 关系的期望为 37。事后逐组检查可选候选，最高也只能达到 26/32。余下六次漏检全部在 MyBatis，四组均无人验证禁止的额外调用，两组带自查的候选也都漏过重复读取。本轮是看过先前结果后设计的回顾性实验；新增模型调用为零。[探测位置、逐次结果和选择依据](evidence/self-review-factorial/repeat-act-selection.json)

### MyBatis 普通重写与执行反馈重写

同一份精确 Stub、空 Verify 的候选作为起点。两组使用相同模型、源码、自查要求，各独立重写三次。反馈组额外获知在测试中执行一次、两次目标调用都通过。六份重写均与起始候选逐字相同，六份均通过原实现。两组对重复读取、额外调用 `wasNull()` 的检出均为 0/3。测试多调用一次 CUT 和 CUT 在一次调用中多读一次依赖是两个不同的执行情形。此单例诊断仅检验这句反馈能否触发修订。[生成前设计](evidence/self-review-factorial/mybatis-rewrite-design.json) · [原始重写与逐次评分](evidence/self-review-factorial/mybatis-rewrite-results.json)

### MyBatis 依赖调用扰动反馈

两组从相同的空 Verify 候选出发，各重写三次，测试始终只调用一次 CUT。临时实现跳过按列名调用 `rs.getObject`，直接用 `LocalDate.now()` 返回当天日期，起始候选在两种实现上均通过。额外的本地探针确认该依赖读取在临时实现中消失。反馈组只获知此运行现象。正式评分沿用两个冻结故障，分别为重复同一次读取和额外调用 `wasNull()`。

| 组别 | 通过原测试 | 检出反馈所用的遗漏 | 检出冻结的重复读取 | 检出冻结的额外调用 |
| --- | ---: | ---: | ---: | ---: |
| 普通自查 | 3/3 | 0/3 | 0/3 | 0/3 |
| 依赖调用反馈 | 3/3 | 3/3 | 3/3 | 0/3 |

反馈组都新增了针对列名和类型的 `verify(rs).getObject("column", LocalDate.class)`，三份普通自查均保留空 Verify。两组均保留原有精确 Stub。检出收益限于同一依赖读取；反馈同时点名了方法并描述执行结果，两者的贡献无法在本对照中拆开。每组三次均为同一道题，未测试切片收益。[设计和扰动校准](evidence/self-review-factorial/mybatis-dependency-feedback-design.json) · [候选和逐次评分](evidence/self-review-factorial/mybatis-dependency-feedback-results.json)

### 单独检验实测反馈的增量

两组都点名按列名调用的 `ResultSet.getObject`。反馈组再获知本地跳过该读取后，起始测试仍通过。两组分别进行了三次新重写。六份候选都保留精确 Stub，通过原测试，并检出反馈所用的漏读。对未提示的冻结故障，仅点名组检出重复读取 3/3，点名加反馈组检出 2/3；两组对额外的 `wasNull()` 均为 0/3。反馈组第三份使用 `atLeastOnce()`，其余五份都验证恰好一次。此例中点名调用已让三份对照补上 Verify，未观察到额外实测反馈带来收益。每组仅三份，不能据一次次数约束的差异判断反馈会降低质量。[固定提示与评分口径](evidence/self-review-factorial/mybatis-named-read-design.json) · [六份重写及逐次评分](evidence/self-review-factorial/mybatis-named-read-results.json)

### 四组消融后的连通性预检

另选 22 个候选时，输入清单的准入标记未通过，停在读取源码之前。随后对逐例审核目录中尚未参加本系列生成对照的全部两例运行 v3。Jib 的 16 个观察重复给出相同的三条路径，其中 Java 版本守卫与默认镜像选择有源码支持，但从返回的 builder 到被断言属性的关系是未知。Cloud Foundry 的 5 个观察均未绑定到继承的入口，补入已审核父类后结果相同。按“具体依赖调用能解释测试实际观察的值”验收，合格 0/2。22 个未运行候选另列。本轮生成次数为零。[筛选清单、观察坐标和路径实例](evidence/self-review-factorial/connected-screen.json)

## v1 原型产物

| 案例 | 从这里读 | 对照问题 |
| --- | --- | --- |
| Zipkin | [可读链](evidence/zipkin/chains.md) · [结构化链](evidence/zipkin/chains.json) | 第 41 行观察异常类型，第 42 行还读取消息。对比两个显式抛出点和两次独立的版本读取。 |
| Apollo | [可读链](evidence/apollo/chains.md) · [结构化链](evidence/apollo/chains.json) | 检查第 80 行调用、灰度分支、内部 helper 和返回对象构造。第 106、107 行分别保留反射读取断点。 |
| Flask fix23 | [可读链](evidence/flask/chains.md) · [结构化链](evidence/flask/chains.json) | 对比 aborter 抛出、aborter 返回后 fallback 抛出、空上下文直接到 fallback 的条件。上下文查询自身也可能传播异常。 |

每个观察保留实际读取、期望和测试端条件。每条路径含有自己的事实编号和依赖边。`[A, "reads", B]` 表示 A 取用了 B，`requires` 连接守卫，`callee_exit` 连接本次可见 helper 的出口，`operand` 连接接收者或实参来源。事实表按观察去重，坐标为逻辑源码路径、行和列，`context` 标识 helper 调用处。Java 列采用 Spoon 位置，Python 列从 1 开始，单位为源行 UTF-8 字节。`on_path` 记录路径上正常完成的调用。可读视图合并相同表达式和已有路径，JSON 保留每个观察和每条边。

## 运行与复核

以下命令在仓库根目录执行。输出可以指向临时目录。Java 使用项目现有的 Spoon 含依赖 JAR 与 JDK，编译的对象只有源码探针。

```bash
exp=experiments/backward-slicing/causal-chain
registry=/home/haon/projects/Stub-Tester/.omx/developer-realistic-registry-max
inventory=e8ed1a717304ae6437602a4da6389aae46d96f4a805bc140883d0a626742811f
jdk=/tmp/mockspec-step5b-tools/jdk/bin
jar=/tmp/mockspec-step5b-tools/spoon.jar
java_input=(--registry "$registry" --inventory "$inventory" --jdk "$jdk" --jar "$jar")
.venv/bin/python -B "$exp/run.py" "${java_input[@]}" --output /tmp/causal-review/zipkin \
  --case 'zipkin2.storage.cassandra.SchemaTest#getKeyspaceMetadata_failsWhenOneVersionLessThan3_11_3@9674c46f'
.venv/bin/python -B "$exp/run.py" "${java_input[@]}" --output /tmp/causal-review/apollo \
  --case 'com.ctrip.framework.apollo.configservice.controller.ConfigFileControllerTest#testQueryConfigWithGrayRelease@67a78efb'
fix23=/home/haon/projects/Stub-Tester/.omx/developer-realistic-registry-max-fix23
.venv/bin/python -B "$exp/run.py" --case flask_308 --output /tmp/causal-review/flask \
  --snapshot "$fix23/formal-snapshots/python-benchmark-new/241ef457f8d071c23e6acd658b684b11b54f13fa955e097d6bebe35dc755f47d"
.venv/bin/python -B "$exp/check_evidence.py" /tmp/causal-review
CAUSAL_REGISTRY="$registry" CAUSAL_INVENTORY="$inventory" CAUSAL_JDK="$jdk" CAUSAL_JAR="$jar" .venv/bin/python -B -m pytest -q -p no:cacheprovider "$exp/test_chains.py"
```

## 源码与边界

[入口](run.py)使用项目的 FrozenDataset 或逐例审核的 Python Adapter。Java 先按测试文件与产品文件同包、同名去掉 Test 后缀的约定选一个候选 CUT，再核对调用的接收类型、方法和参数数目。宿主也可以用 `--cut` 指定获准的产品文件。Python 使用审核任务的 MUT 片段和可见 import。案例 ID、预期行号和对照答案仅用于选择输入与[独立验收](check_evidence.py)。

[Java 前端](java_front.py)复用 spoon-preflight 的语法投影，并补充声明身份及坐标。[Python 前端](python_front.py)复用 criteria 的测试观察定位和 path-pilot 的行号换算。[共享切片器](chain.py)沿有界分支记录赋值来源和守卫；[观察绑定与回溯](observe.py)从匹配的出口逆向遍历数据和控制依赖，只交付本观察所用事实及路径旁注。外部边界停在可见调用点，动态绑定、外部写入、反射别名及截断会留下局部未知。

- 单观察默认最多保留 **4 条路径**，可用 `--limit 1..64` 调整。内部对不同出口交错取样，循环只分析零次或一次。连续分支在构造中也受限，同时受调用深度和分析步数限制。触及上限时记录源码位置，替代路径不保证穷尽。
- Java 当前展开已选 CUT 单元中可绑定的方法，跟踪显式抛出及 helper 传播。普通 Java `try` 下进入正常路径，`?:` 按守卫选择一侧；已定位实参的测试端来源和先前接收者调用只作为上下文，不解释其外部状态。Java 隐式异常和 catch 分派、finally、资源自动关闭、跨文件分派，以及第三方 getter 或解码 API 的具体语义仍不在验证范围。Apollo 返回路径是候选解释，状态码读取与 JSON 转换的实现不可见。
- Python 前端也用[测试端加载器绑定](python_loaders.py)核对选定 CUT 的函数、源码范围及可见别名，并识别循环体内的成员关系和身份比较。Python 支持顶层可绑定函数、简单局部与字段、显式 return/raise、受支持的 try/except 和 pytest.raises。外部调用抛出的类型或消息为条件式终点。复杂别名、动态类型层次、finally、生成器及跨迭代状态仍有限。
- 已验收重赋值、切换观察调用、切换守卫、正常和异常出口、直接字段读写、未知外部写入、无观察和路径截断。生产 Scenario Agent、全量数据集与下游生成质量不在本实验验收范围。


### 离线 Markdown 交付预览

已冻结的 Base Prompt 和同例 v3 JSON 可直接通过交付层生成完整 Prompt：

```sh
python experiments/backward-slicing/causal-chain/delivery.py BASE_PROMPT HINTS_JSON > preview.txt
```

[交付函数和模板](delivery.py) 复用 Base 的槽位协议、残缺测试与获准 CUT，仅替换末尾导航区。简报常规预算为 1500 UTF-8 字节，单条保底路径最多 2000 字节。先展开观察内的共享上下文，再按调用和方法合并候选。matches 指该观察在归档里列有这条路径。坐标按源码行号排序，跨方法调用的实际执行次序仍需沿源码判断。超限时先简写观察、边界和依赖，再按路径取舍，在 Boundary 标出省略数量。有显式出口时将隐式异常传播折叠到 Boundary。超长候选逐步缩短表达式，必要时保留一条并标明预算省略。缺少观察关联的守卫或依赖时逐字节返回 Base。此入口只写标准输出。

前作 Java 和 Python 双文件工作区协议使用同一入口的 `--workspace-task`，第一个输入改为同例冻结的 `TASK.md`。Base 直接使用原文件；增强组仅在简报存在时追加 Scope、Authority、Slot boundary 和简报正文。该文本供 OpenCode 的工作区任务入口读取。两个输出槽位和原有测试反馈循环均由前作工作区提供。

**OpenCode 四例配对小试。** 两组均使用 DeepSeek V4 Pro、300 秒预算和同一 Java 镜像。八份双文件候选全部通过原测试，独立见证回放显示四对均命中目标分支。两组按角色覆盖相同的参考 Stub 行为；Jib 增强组使用接口 mock 替代参考具体类型。交互验证的遗漏与额外断言分别逐项核对。每例每组各生成一次。[候选、分支见证、忠实度核对及实际 token](evidence/opencode-markdown-paired/results.json)
