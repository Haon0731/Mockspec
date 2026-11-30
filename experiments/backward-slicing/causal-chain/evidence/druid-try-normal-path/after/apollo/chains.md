# com.ctrip.framework.apollo.configservice.controller.ConfigFileControllerTest#testQueryConfigWithGrayRelease@67a78efb

- `src/main/java/com/ctrip/framework/apollo/configservice/controller/ConfigFileController.java`
- `src/test/java/com/ctrip/framework/apollo/configservice/controller/ConfigFileControllerTest.java`

## value · ConfigFileControllerTest.java:104:5

`Assert.assertEquals(HttpStatus.OK, response.getStatusCode())`

- 本次调用 · ConfigFileControllerTest.java:80:9 · `configFileController.queryConfigAsJson(someAppId, someClusterName, someNamespace, someDataCenter, someClientIp, someClientLabel, someRequest, someResponse)`
- 测试端读取或转换 CUT 返回值的实现不可见，最终等值关系仍待核实。

**P1**

- 返回 · ConfigFileController.java:162:5 · `new ResponseEntity<>(result, jsonResponseHeaders, HttpStatus.OK)`
- 取值 · ConfigFileController.java:154:12 · `result = queryConfig(ConfigFileController.ConfigFileOutputFormat.JSON, appId, clusterName, namespace, dataCenter, clientIp, clientLabel, request, response)`
- 进入 CUT · ConfigFileController.java:155:9 · `queryConfig(ConfigFileController.ConfigFileOutputFormat.JSON, appId, clusterName, namespace, dataCenter, clientIp, clientLabel, request, response)`
- 返回 · ConfigFileController.java:187:7 · `loadConfig(outputFormat, appId, clusterName, namespace, dataCenter, clientIp, clientLabel, request, response)`
- 进入 CUT · ConfigFileController.java:187:14 · `loadConfig(outputFormat, appId, clusterName, namespace, dataCenter, clientIp, clientLabel, request, response)`
- 返回 · ConfigFileController.java:254:5 · `result`
- 取值 · ConfigFileController.java:250:9 · `result = ConfigFileController.GSON.toJson(apolloConfig.getConfigurations())`
- 初始化 · ConfigFileController.java:80:36 · `new Gson()`
- 取值 · ConfigFileController.java:234:18 · `apolloConfig = configController.queryConfig(appId, clusterName, namespace, dataCenter, "-1", clientIp, clientLabel, null, request, response)`
- 测试输入 · ConfigFileControllerTest.java:51:24 · `someAppId = "someAppId"`
- 测试输入 · ConfigFileControllerTest.java:52:30 · `someClusterName = "someClusterName"`
- 取值 · ConfigFileController.java:172:5 · `namespace = namespaceUtil.normalizeNamespace(appId, namespace)`
- 取值 · ConfigFileController.java:170:5 · `namespace = namespaceUtil.filterNamespaceName(namespace)`
- 测试输入 · ConfigFileControllerTest.java:53:28 · `someNamespace = "someNamespace"`
- 测试输入 · ConfigFileControllerTest.java:54:29 · `someDataCenter = "someDataCenter"`
- 测试输入 · ConfigFileControllerTest.java:55:27 · `someClientIp = "10.1.1.1"`
- 测试输入 · ConfigFileControllerTest.java:56:30 · `someClientLabel = "myLabel"`
- 条件 · ConfigFileController.java:243:13 · `ConfigFileController.ConfigFileOutputFormat.JSON · outputFormat`
- 条件 · ConfigFileController.java:237:9 · `false · (apolloConfig == null) || (apolloConfig.getConfigurations() == null)`
- 条件 · ConfigFileController.java:237:9 · `false · (apolloConfig == null)`
- 条件 · ConfigFileController.java:185:9 · `true · hasGrayReleaseRule`
- 取值 · ConfigFileController.java:179:13 · `hasGrayReleaseRule = grayReleaseRulesHolder.hasGrayReleaseRule(appId, clientIp, namespace)`
- 条件 · ConfigFileController.java:174:9 · `false · Strings.isNullOrEmpty(clientIp)`
- 初始化 · ConfigFileController.java:113:27 · `new HttpHeaders()`
- 条件 · ConfigFileController.java:158:9 · `false · result == null`
- 路径上 · ConfigFileController.java:186:7 · `normal completion · Tracer.logEvent("ConfigFile.Cache.GrayRelease", cacheKey)`

**P2**

- 返回 · ConfigFileController.java:162:5 · `new ResponseEntity<>(result, jsonResponseHeaders, HttpStatus.OK)`
- 返回 · ConfigFileController.java:227:5 · `result`
- 取值 · ConfigFileController.java:192:12 · `result = localCache.getIfPresent(cacheKey)`
- 取值 · ConfigFileController.java:182:12 · `cacheKey = assembleCacheKey(outputFormat, appId, clusterName, namespace, dataCenter)`
- 进入 CUT · ConfigFileController.java:182:23 · `assembleCacheKey(outputFormat, appId, clusterName, namespace, dataCenter)`
- 返回 · ConfigFileController.java:265:5 · `ConfigFileController.STRING_JOINER.join(keyParts)`
- 取值 · ConfigFileController.java:260:18 · `keyParts = Lists.newArrayList(outputFormat.getValue(), appId, clusterName, namespace)`
- 调用 · ConfigFileController.java:261:9 · `Lists.newArrayList(outputFormat.getValue(), appId, clusterName, namespace)`
- 进入 CUT · ConfigFileController.java:261:28 · `outputFormat.getValue()`
- 返回 · ConfigFileController.java:300:7 · `value`
- 条件 · ConfigFileController.java:262:9 · `true · !Strings.isNullOrEmpty(dataCenter)`
- 条件 · ConfigFileController.java:174:9 · `false · Strings.isNullOrEmpty(clientIp)`
- 条件 · ConfigFileController.java:185:9 · `false · hasGrayReleaseRule`
- 条件 · ConfigFileController.java:195:9 · `false · Strings.isNullOrEmpty(result)`
- 条件 · ConfigFileController.java:158:9 · `false · result == null`
- 路径上 · ConfigFileController.java:263:7 · `normal completion · keyParts.add(dataCenter)`
- 路径上 · ConfigFileController.java:224:7 · `normal completion · Tracer.logEvent("ConfigFile.Cache.Hit", cacheKey)`
- 共用步骤 · ConfigFileController.java 154, 155, 172, 170, 179, 113 / ConfigFileControllerTest.java 51, 52, 53, 54, 55

**P3**

- 返回 · ConfigFileController.java:159:7 · `NOT_FOUND_RESPONSE`
- 初始化 · ConfigFileController.java:115:26 · `new ResponseEntity<>(HttpStatus.NOT_FOUND)`
- 条件 · ConfigFileController.java:158:9 · `true · result == null`
- 返回 · ConfigFileController.java:187:7 · `loadConfig(outputFormat, appId, clusterName, namespace, dataCenter, clientIp, clientLabel, request, response)`
- 返回 · ConfigFileController.java:238:7 · `null`
- 条件 · ConfigFileController.java:237:9 · `true · (apolloConfig == null) || (apolloConfig.getConfigurations() == null)`
- 条件 · ConfigFileController.java:237:9 · `true · (apolloConfig == null)`
- 条件 · ConfigFileController.java:185:9 · `true · hasGrayReleaseRule`
- 条件 · ConfigFileController.java:174:9 · `false · Strings.isNullOrEmpty(clientIp)`
- 路径上 · ConfigFileController.java:186:7 · `normal completion · Tracer.logEvent("ConfigFile.Cache.GrayRelease", cacheKey)`
- 共用步骤 · ConfigFileController.java 154, 155, 187, 234, 172, 170, 179 / ConfigFileControllerTest.java 51, 52, 53, 54, 55, 56

**P4**

- 返回 · ConfigFileController.java:159:7 · `NOT_FOUND_RESPONSE`
- 条件 · ConfigFileController.java:158:9 · `true · result == null`
- 返回 · ConfigFileController.java:227:5 · `result`
- 返回 · ConfigFileController.java:265:5 · `ConfigFileController.STRING_JOINER.join(keyParts)`
- 返回 · ConfigFileController.java:300:7 · `value`
- 条件 · ConfigFileController.java:262:9 · `true · !Strings.isNullOrEmpty(dataCenter)`
- 条件 · ConfigFileController.java:174:9 · `false · Strings.isNullOrEmpty(clientIp)`
- 条件 · ConfigFileController.java:185:9 · `false · hasGrayReleaseRule`
- 条件 · ConfigFileController.java:195:9 · `false · Strings.isNullOrEmpty(result)`
- 路径上 · ConfigFileController.java:263:7 · `normal completion · keyParts.add(dataCenter)`
- 路径上 · ConfigFileController.java:224:7 · `normal completion · Tracer.logEvent("ConfigFile.Cache.Hit", cacheKey)`
- 共用步骤 · ConfigFileController.java 115, 154, 155, 192, 182, 260, 261, 172, 170, 179 / ConfigFileControllerTest.java 51, 52, 53, 54, 55
- Unknown · ConfigFileControllerTest.java:104:5 · observed accessor or conversion semantics unavailable · response.getStatusCode()
- Unknown · ConfigFileControllerTest.java:104:5 · observation path limit 4; more alternatives exist
- Unknown · ConfigFileController.java:185:9 · branch expansion limit reached here
- Unknown · ConfigFileController.java:217:32 · loop limited to zero or one iteration · watchedKeys
- Unknown · ConfigFileController.java:195:9 · branch expansion limit reached here
- Unknown · ConfigFileController.java:158:9 · branch expansion limit reached here

## value · ConfigFileControllerTest.java:105:5

`Assert.assertEquals(configurations, ConfigFileControllerTest.GSON.fromJson(response.getBody(), responseType))`

- 本次调用 · ConfigFileControllerTest.java:80:9 · `configFileController.queryConfigAsJson(someAppId, someClusterName, someNamespace, someDataCenter, someClientIp, someClientLabel, someRequest, someResponse)`
- 测试端读取或转换 CUT 返回值的实现不可见，最终等值关系仍待核实。
- 同一候选路径 P3
- 同一候选路径 P1
- 同一候选路径 P2
- 同一候选路径 P4
- Unknown · ConfigFileControllerTest.java:105:5 · observed accessor or conversion semantics unavailable · ConfigFileControllerTest.GSON.fromJson(response.getBody(), responseType)
- Unknown · ConfigFileControllerTest.java:105:5 · observed accessor or conversion semantics unavailable · response.getBody()
- Unknown · ConfigFileControllerTest.java:105:5 · observation path limit 4; more alternatives exist
- Unknown · ConfigFileController.java:185:9 · branch expansion limit reached here
- Unknown · ConfigFileController.java:217:32 · loop limited to zero or one iteration · watchedKeys
- Unknown · ConfigFileController.java:195:9 · branch expansion limit reached here
- Unknown · ConfigFileController.java:158:9 · branch expansion limit reached here

## value · ConfigFileControllerTest.java:106:5

`Assert.assertTrue(watchedKeys2CacheKey.isEmpty())`

- Unknown · ConfigFileControllerTest.java:72:13 · state or alias has no established producing invocation · ((Multimap<String, String>) (ReflectionTestUtils.getField(configFileController, "watchedKeys2CacheKey")))

## value · ConfigFileControllerTest.java:107:5

`Assert.assertTrue(cacheKey2WatchedKeys.isEmpty())`

- Unknown · ConfigFileControllerTest.java:75:13 · state or alias has no established producing invocation · ((Multimap<String, String>) (ReflectionTestUtils.getField(configFileController, "cacheKey2WatchedKeys")))

