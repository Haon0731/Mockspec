# org.apache.druid.data.input.avro.SchemaRegistryBasedAvroBytesDecoderTest#testParse@99198c02

- `src/main/java/org/apache/druid/data/input/avro/SchemaRegistryBasedAvroBytesDecoder.java`
- `src/test/java/org/apache/druid/data/input/avro/SchemaRegistryBasedAvroBytesDecoderTest.java`

## value · SchemaRegistryBasedAvroBytesDecoderTest.java:53:5

`Assert.assertEquals(someAvroDatum.get("id"), actual.get("id"))`

- 本次调用 · SchemaRegistryBasedAvroBytesDecoderTest.java:52:28 · `new SchemaRegistryBasedAvroBytesDecoder(registry).parse(bb)`
- 测试端读取或转换 CUT 返回值的实现不可见，最终等值关系仍待核实。

**P1**

- 返回 · SchemaRegistryBasedAvroBytesDecoder.java:81:7 · `reader.read(null, DecoderFactory.get().binaryDecoder(bytes.array(), offset, length, null))`
- 取值 · SchemaRegistryBasedAvroBytesDecoder.java:80:34 · `reader = new GenericDatumReader<>(schema)`
- 取值 · SchemaRegistryBasedAvroBytesDecoder.java:79:14 · `schema = (parsedSchema instanceof AvroSchema) ? ((AvroSchema) (parsedSchema)).rawSchema() : null`
- 选中表达式 · SchemaRegistryBasedAvroBytesDecoder.java:79:60 · `((AvroSchema) (parsedSchema)).rawSchema()`
- 取值 · SchemaRegistryBasedAvroBytesDecoder.java:78:20 · `parsedSchema = registry.getSchemaById(id)`
- 取值 · SchemaRegistryBasedAvroBytesDecoder.java:75:11 · `id = bytes.getInt()`
- 测试实参 · SchemaRegistryBasedAvroBytesDecoderTest.java:52:84 · `bb is the argument here`
- 测试实参来源 · SchemaRegistryBasedAvroBytesDecoderTest.java:48:21 · `bb = ByteBuffer.allocate(bytes.length + 5).put(((byte) (0))).putInt(1234).put(bytes)`
- 实参接收者先前调用（效果未知） · SchemaRegistryBasedAvroBytesDecoderTest.java:49:5 · `bb.rewind()`
- 条件 · SchemaRegistryBasedAvroBytesDecoder.java:79:23 · `true · parsedSchema instanceof AvroSchema`
- 取值 · SchemaRegistryBasedAvroBytesDecoder.java:77:11 · `offset = bytes.position() + bytes.arrayOffset()`
- 取值 · SchemaRegistryBasedAvroBytesDecoder.java:76:11 · `length = (bytes.limit() - 1) - 4`
- 路径上 · SchemaRegistryBasedAvroBytesDecoder.java:74:7 · `normal completion · bytes.get()`

**P2**

- 返回 · SchemaRegistryBasedAvroBytesDecoder.java:81:7 · `reader.read(null, DecoderFactory.get().binaryDecoder(bytes.array(), offset, length, null))`
- 选中表达式 · SchemaRegistryBasedAvroBytesDecoder.java:79:102 · `null`
- 条件 · SchemaRegistryBasedAvroBytesDecoder.java:79:23 · `false · parsedSchema instanceof AvroSchema`
- 路径上 · SchemaRegistryBasedAvroBytesDecoder.java:74:7 · `normal completion · bytes.get()`
- 共用步骤 · SchemaRegistryBasedAvroBytesDecoder.java 80, 79, 78, 75, 77, 76 / SchemaRegistryBasedAvroBytesDecoderTest.java 52, 48, 49
- Unknown · SchemaRegistryBasedAvroBytesDecoderTest.java:53:5 · observed accessor or conversion semantics unavailable · actual.get("id")
- Unknown · SchemaRegistryBasedAvroBytesDecoder.java:75:16 · external receiver state/result unresolved after visible calls · bytes.getInt()
- Unknown · SchemaRegistryBasedAvroBytesDecoder.java:79:60 · external result semantics unavailable · ((AvroSchema) (parsedSchema)).rawSchema()
- Unknown · SchemaRegistryBasedAvroBytesDecoder.java:81:67 · external receiver state/result unresolved after visible calls · bytes.array()
- Unknown · SchemaRegistryBasedAvroBytesDecoder.java:77:20 · external receiver state/result unresolved after visible calls · bytes.position()
- Unknown · SchemaRegistryBasedAvroBytesDecoder.java:77:39 · external receiver state/result unresolved after visible calls · bytes.arrayOffset()
- Unknown · SchemaRegistryBasedAvroBytesDecoder.java:76:20 · external receiver state/result unresolved after visible calls · bytes.limit()
- Unknown · SchemaRegistryBasedAvroBytesDecoder.java:81:14 · external result semantics unavailable · reader.read(null, DecoderFactory.get().binaryDecoder(bytes.array(), offset, length, null))
- Unknown · SchemaRegistryBasedAvroBytesDecoder.java:73:5 · Java catch dispatch and implicit exceptions unresolved; normal try body only

## value · SchemaRegistryBasedAvroBytesDecoderTest.java:54:5

`Assert.assertEquals(someAvroDatum.get("eventType").toString(), actual.get("eventType").toString())`

- 本次调用 · SchemaRegistryBasedAvroBytesDecoderTest.java:52:28 · `new SchemaRegistryBasedAvroBytesDecoder(registry).parse(bb)`
- 测试端读取或转换 CUT 返回值的实现不可见，最终等值关系仍待核实。
- 同一候选路径 P1
- 同一候选路径 P2
- Unknown · SchemaRegistryBasedAvroBytesDecoderTest.java:54:5 · observed accessor or conversion semantics unavailable · actual.get("eventType").toString()
- Unknown · SchemaRegistryBasedAvroBytesDecoderTest.java:54:5 · observed accessor or conversion semantics unavailable · actual.get("eventType")
- Unknown · SchemaRegistryBasedAvroBytesDecoder.java:75:16 · external receiver state/result unresolved after visible calls · bytes.getInt()
- Unknown · SchemaRegistryBasedAvroBytesDecoder.java:79:60 · external result semantics unavailable · ((AvroSchema) (parsedSchema)).rawSchema()
- Unknown · SchemaRegistryBasedAvroBytesDecoder.java:81:67 · external receiver state/result unresolved after visible calls · bytes.array()
- Unknown · SchemaRegistryBasedAvroBytesDecoder.java:77:20 · external receiver state/result unresolved after visible calls · bytes.position()
- Unknown · SchemaRegistryBasedAvroBytesDecoder.java:77:39 · external receiver state/result unresolved after visible calls · bytes.arrayOffset()
- Unknown · SchemaRegistryBasedAvroBytesDecoder.java:76:20 · external receiver state/result unresolved after visible calls · bytes.limit()
- Unknown · SchemaRegistryBasedAvroBytesDecoder.java:81:14 · external result semantics unavailable · reader.read(null, DecoderFactory.get().binaryDecoder(bytes.array(), offset, length, null))
- Unknown · SchemaRegistryBasedAvroBytesDecoder.java:73:5 · Java catch dispatch and implicit exceptions unresolved; normal try body only

## value · SchemaRegistryBasedAvroBytesDecoderTest.java:55:5

`Assert.assertEquals(someAvroDatum.get("someInt"), actual.get("someInt"))`

- 本次调用 · SchemaRegistryBasedAvroBytesDecoderTest.java:52:28 · `new SchemaRegistryBasedAvroBytesDecoder(registry).parse(bb)`
- 测试端读取或转换 CUT 返回值的实现不可见，最终等值关系仍待核实。
- 同一候选路径 P1
- 同一候选路径 P2
- Unknown · SchemaRegistryBasedAvroBytesDecoderTest.java:55:5 · observed accessor or conversion semantics unavailable · actual.get("someInt")
- Unknown · SchemaRegistryBasedAvroBytesDecoder.java:75:16 · external receiver state/result unresolved after visible calls · bytes.getInt()
- Unknown · SchemaRegistryBasedAvroBytesDecoder.java:79:60 · external result semantics unavailable · ((AvroSchema) (parsedSchema)).rawSchema()
- Unknown · SchemaRegistryBasedAvroBytesDecoder.java:81:67 · external receiver state/result unresolved after visible calls · bytes.array()
- Unknown · SchemaRegistryBasedAvroBytesDecoder.java:77:20 · external receiver state/result unresolved after visible calls · bytes.position()
- Unknown · SchemaRegistryBasedAvroBytesDecoder.java:77:39 · external receiver state/result unresolved after visible calls · bytes.arrayOffset()
- Unknown · SchemaRegistryBasedAvroBytesDecoder.java:76:20 · external receiver state/result unresolved after visible calls · bytes.limit()
- Unknown · SchemaRegistryBasedAvroBytesDecoder.java:81:14 · external result semantics unavailable · reader.read(null, DecoderFactory.get().binaryDecoder(bytes.array(), offset, length, null))
- Unknown · SchemaRegistryBasedAvroBytesDecoder.java:73:5 · Java catch dispatch and implicit exceptions unresolved; normal try body only

## value · SchemaRegistryBasedAvroBytesDecoderTest.java:56:5

`Assert.assertEquals(someAvroDatum.get("someLong"), actual.get("someLong"))`

- 本次调用 · SchemaRegistryBasedAvroBytesDecoderTest.java:52:28 · `new SchemaRegistryBasedAvroBytesDecoder(registry).parse(bb)`
- 测试端读取或转换 CUT 返回值的实现不可见，最终等值关系仍待核实。
- 同一候选路径 P1
- 同一候选路径 P2
- Unknown · SchemaRegistryBasedAvroBytesDecoderTest.java:56:5 · observed accessor or conversion semantics unavailable · actual.get("someLong")
- Unknown · SchemaRegistryBasedAvroBytesDecoder.java:75:16 · external receiver state/result unresolved after visible calls · bytes.getInt()
- Unknown · SchemaRegistryBasedAvroBytesDecoder.java:79:60 · external result semantics unavailable · ((AvroSchema) (parsedSchema)).rawSchema()
- Unknown · SchemaRegistryBasedAvroBytesDecoder.java:81:67 · external receiver state/result unresolved after visible calls · bytes.array()
- Unknown · SchemaRegistryBasedAvroBytesDecoder.java:77:20 · external receiver state/result unresolved after visible calls · bytes.position()
- Unknown · SchemaRegistryBasedAvroBytesDecoder.java:77:39 · external receiver state/result unresolved after visible calls · bytes.arrayOffset()
- Unknown · SchemaRegistryBasedAvroBytesDecoder.java:76:20 · external receiver state/result unresolved after visible calls · bytes.limit()
- Unknown · SchemaRegistryBasedAvroBytesDecoder.java:81:14 · external result semantics unavailable · reader.read(null, DecoderFactory.get().binaryDecoder(bytes.array(), offset, length, null))
- Unknown · SchemaRegistryBasedAvroBytesDecoder.java:73:5 · Java catch dispatch and implicit exceptions unresolved; normal try body only

