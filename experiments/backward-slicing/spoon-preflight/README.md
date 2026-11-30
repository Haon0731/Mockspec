# Java 源码切片前置验收

本记录供复核 Stage 1 的 Apollo Case 5、Zipkin Case 6 和 Prompt 回退使用。两例从冻结 Base 包取得相同测试上下文，再通过 FrozenDataset 复核实际解析的测试和 CUT。使用 Spoon noClasspath 解析单个源码单元。四次检查均通过，生成调用为零。

| 验收 | 旧 WALA 交付 | 本次源码证据 | 导航区字节，旧 → 新 |
|---|---|---|---:|
| Apollo 正常返回 | 正文观察搜索到 50,000 节点，视图中没有灰度守卫 | 测试 104、105 都读取第 80 行的 response。入口 155 → 同类 queryConfig 187 → 同类 loadConfig 234；234 是对 configController 的外部调用。| 25,713 → 1,541 |
| Zipkin 异常 | 类型观察停在入口，消息观察仅命中第 96 行 | 测试 41 的异常类型可对应 96、98；42 的消息模板只对应 98。| 3,954 → 1,489 |
| 只调用 void | 同输入 Base | 归档 SampleTest 第 3 行入口、Sample 第 3 行 store.update()；门控传 None，完整 Prompt UTF-8 字节相同。| Base → Base |
| 有无关观察 | 同输入 Base | 在上述对照加入独立的 assertTrue(true)，关联路径仍为空，完整 Prompt 字节相同。| Base → Base |

Apollo 的简报选取一条候选路径。170、172 两次名称转换的结果进入 179 的灰度查询，185 为真走 187。234 返回的对象及配置须绕过 237 的空值退出，243 选择 JSON，250 生成正文，254 返回，外层 158 为假到达 162。第 91 行的第二次调用绑定到另一个变量。测试 106、107 观察反射取出的缓存，本检查在该别名关系处中断，两条观察没有获得响应正文的路径。[实际简报](evidence/apollo/brief.md) · [逐观察完整候选事实](evidence/apollo/facts.json)

Zipkin 从 41 的 lambda 进入 Schema.getKeyspaceMetadata。93–95 从会话取元数据、遍历条目并读版本。96 为真时异常类型符合，消息前缀与测试 42 的期望冲突；走低版本分支要先绕过 96，再在 97 满足版本条件，98–100 使用当前条目的键和版本构造消息。模板匹配只说明该出口可产生这种格式，具体键和版本仍受测试字面值约束。循环只刻画一个候选条目，未求解所有先前迭代。[实际简报](evidence/zipkin/brief.md) · [逐观察完整候选事实](evidence/zipkin/facts.json)

两份简报均检查了交互验证和次数指令。这个检查覆盖交付文本；Jib 历史上出现的额外次数断言是否仍会由模型自行生成，需在后续生成对比中单独评阅。两项负对照使用合成源码，各自与相同输入的 Base 比较。[无观察回执](evidence/no-observation/facts.json) · [无关观察回执](evidence/unrelated-observation/facts.json)

## 复现

从仓库根目录执行以下命令。指定本机已有的 JDK 21、含依赖的 Spoon JAR、可信冻结 registry 和 Stage 1 恢复包。只编译探针，测试与产品源码作为文本解析。

```bash
.venv/bin/python experiments/backward-slicing/spoon-preflight/preflight.py \
  --jdk /tmp/mockspec-step5b-tools/jdk/bin \
  --jar /tmp/mockspec-step5b-tools/spoon.jar \
  --registry /home/haon/projects/Stub-Tester/.omx/developer-realistic-registry-max \
  --inputs out/mockbench-study/navigation-v2-issue37-fix23-restored \
  --output /tmp/spoon-preflight
```

preflight.py 固定两个 Stage 1 Base 摘要，逐字节复建 Base，选取这两个研究问题指定的 CUT 类。SliceAst.java 提供语句和表达式的 Spoon 位置、角色、接收者和参数。slice_paths.py 在所选方法内传播局部值及其控制条件，最多展开两层同类 helper；观察点从候选出口取回有贡献的事实。事实表保留关系次序，简报有 2,048 字节上限。同类重载按名称及参数个数唯一绑定，入选正常路径取最短见证，异常观察保留类型或消息对应的候选。acceptance.py 独立核验行号、守卫、观察归属及最终 Prompt。原 WALA 包沿用原序列化方式。

结果仅覆盖本表。入口绑定针对直线测试里的局部定义，异常匹配覆盖样本中的精确构造类型和显式消息模板。尚未验收重赋值后的测试入口、异常子类、跨迭代状态或一般堆别名。生产入口、目标测试执行和生成指标均在本次研究范围之外。
