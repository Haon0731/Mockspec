# Druid Avro：Java try 正常路径的修复与复核

这是只做源码切片和局部回归的新留证。输入是 Java 冻结案例
`org.apache.druid.data.input.avro.SchemaRegistryBasedAvroBytesDecoderTest#testParse@99198c02`，
快照 `e8dabd94929cdcb8e12fb5cd9b37495a9c697a7d3672f999872ed9f58d8125e0`。
运行仍使用项目的审核加载器，本实验切片器仅接收其遮蔽测试及已选 CUT。没有读取原测试、
生成候选或变异数据作为切片输入，没有执行生成测试或调用外部模型。

## 修复前与修复后

[同一个 `id` 断言的完整 v3 JSON 对照](id-observation.before-after.json) ·
[修复前四观察](before/druid/hints.json) · [修复后四观察](after/druid/hints.json) ·
[修复后逐边源证据](after/druid/chains.json) · [可读路径](after/druid/chains.md)

- **修复前：** 四个观察都绑定到测试第 52 行，定位到 CUT 第 71 行的 `parse`，但均是
  `paths: []`。Spoon 已投影 CUT 第 73 行 `Try` 的 `BODY` 和 `CATCH`，
  前端却只发出 `gap`，共享切片器根本未收到第 74–81 行。观察绑定不是断点。
- **修复后：** 普通 Java `try` 保留正常执行分支，遇到清理型结构不假装穿透，
  不解析 Java `catch` 分派；按守卫只求值 `?:` 的一侧。每个字段收到两个条件式返回
  候选，分别是 `rawSchema()` 路径和 `null` 路径。后者只表示源码中传入了 `null`，
  不是已证明能正常解码或满足断言。

## `id` 字段的逐步证据

逻辑文件，以下用 T / C 简记：

- **T** `src/test/java/org/apache/druid/data/input/avro/SchemaRegistryBasedAvroBytesDecoderTest.java`
- **C** `src/main/java/org/apache/druid/data/input/avro/SchemaRegistryBasedAvroBytesDecoder.java`

| 位置 | 可以从源码得出的关系 | 不作的推断 |
| --- | --- | --- |
| T:53 → T:52 → C:71、81 | `actual.get("id")` 的接收者 `actual` 是该次 `parse(bb)` 的返回引用；CUT 正常返回表达式为 `reader.read(null, …)`。 | `GenericRecord.get` 和 Avro 读取实现未展开；不证明 `"id"` 的返回值或断言等值。 |
| C:81 → C:80 | `reader.read` 使用 C:80 构造的 `GenericDatumReader<>(schema)`，另一实参是同一行的 `binaryDecoder` 返回值。 | 不把外部解码 API 后面的运行行为当成已知。 |
| C:81 → C:76–77 | `binaryDecoder` 使用 `bytes.array()`、`offset = position + arrayOffset`、`length = limit - 1 - 4`。 | 值与缓冲区状态受外部 API 决定，未静态求值。 |
| C:80 → C:79 → C:78 | `registry.getSchemaById(id)` 产生 `parsedSchema`。当 `parsedSchema instanceof AvroSchema` 为真，作为 `rawSchema()` 的接收者，其返回的 `schema` 传入 reader；为假只选 `null`，仍保留守卫对查询结果的依赖。 | `rawSchema` 体、查询实现、`null` 分支的运行可行性不证明；不推导调用次数或 Verify 要求。 |
| C:78 → C:75；C:74 | 查询实参 `id` 来自 `bytes.getInt()`。同一接收者的 `bytes.get()` 先发生，但它的返回值没被读取，仅列为路径调用。 | 不凭调用名模拟缓冲区位置或字节序。 |
| C:75 → T:52、48、49 | C:75 的接收者是由调用传入的 `bb`。T:48 显示 `put((byte) 0).putInt(1234).put(bytes)`，T:49 有同一局部接收者的 `bb.rewind()`。结构化链将两处标为来源和先前接收者调用，不是直接到达定义。 | 因为未展开/建模 `ByteBuffer` 实现，`getInt() == 1234` 是可验证假设，不是切片证明。 |

T:54 的 `eventType`（额外经过 `toString()`）、T:55 的 `someInt`、
T:56 的 `someLong` 与 T:53 **共用同一组两条候选和同一条 Avro 主链**。各自的
测试端 getter/转换断点不同。C:73、83–84 的隐式异常与处理器分派仍未证明。

## 验证和边界

- [修复前回归](before/pytest.log)：12 通过；[新增通用回归的红测](before/new-behavior-tests.log)：2 失败，
  其中正常返回用例无路径，另一个未能区分不建模的 finally 与 catch；[修复后回归](after/pytest.log)：15 通过，
  增加两项通用行为测试和一项审核 Druid 的独立端到端测试。
- [历史检查通过](after/check-evidence.log)。[机器对照](regression.json)：Zipkin 和 Flask 的 v1/v3
  JSON 字节一致；Apollo 的路径、守卫与出口一致，v3 只把两处 getter 未知从笼统描述改为具体表达式。
- 8 份前后 v3 报告均通过原 JSON Schema。既有 held-out 的设计和结果文件及 Schema
  的 [原始校验和](before/prior-records.sha256) 与 [Schema 校验和](before/schema.sha256) 复核无变更。
- 从项目根目录按 [实验运行说明](../../README.md#运行与复核) 使用同一 Java registry、inventory、
  JDK 和 Spoon 参数，`--case` 取本页开头指定的稳定 ID，在新 `--output` 目录各运行一次
  默认模式和 `--agent-view`。本轮不扩跑，不评价 Mock 生成质量。
