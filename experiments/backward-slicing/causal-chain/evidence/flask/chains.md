# flask_308

- `src/src/flask/helpers.py`
- `tests/test_308abort.py`

## type · test_308abort.py:102:10

`pytest.raises(Exception)`

- 本次调用 · test_308abort.py:103:9 · `abort(code, *args, **kwargs)`

**P1**

- 传播 · helpers.py:282:9 · `if _cv_app.get(None) raises; type and message supplied at boundary`

**P2**

- 传播 · helpers.py:283:9 · `if ctx.app.aborter(code, *args, **kwargs) raises; type and message supplied at boundary`
- 取值 · helpers.py:282:9 · `(ctx := _cv_app.get(None))`
- 条件 · helpers.py:282:8 · `true · (ctx := _cv_app.get(None)) is not None`

**P3**

- 传播 · helpers.py:285:5 · `if _wz_abort(code, *args, **kwargs) raises; type and message supplied at boundary`
- 条件 · helpers.py:282:8 · `false · (ctx := _cv_app.get(None)) is not None`
- 共用步骤 · helpers.py 282

**P4**

- 传播 · helpers.py:285:5 · `if _wz_abort(code, *args, **kwargs) raises; type and message supplied at boundary`
- 条件 · helpers.py:282:8 · `true · (ctx := _cv_app.get(None)) is not None`
- 路径上 · helpers.py:283:9 · `normal completion · ctx.app.aborter(code, *args, **kwargs)`
- 共用步骤 · helpers.py 282

## message · test_308abort.py:120:9

`f'Aborted with {code}' in str(exc_info.value)`

- 测试条件 · test_308abort.py:111:8 · true · has_app_context
- 本次调用 · test_308abort.py:103:9 · `abort(code, *args, **kwargs)`
- 同一候选路径 P1
- 同一候选路径 P2
- 同一候选路径 P3
- 同一候选路径 P4

## message · test_308abort.py:126:9

`f'Werkzeug abort {code}' in str(exc_info.value)`

- 测试条件 · test_308abort.py:111:8 · false · has_app_context
- 本次调用 · test_308abort.py:103:9 · `abort(code, *args, **kwargs)`
- 同一候选路径 P1
- 同一候选路径 P2
- 同一候选路径 P3
- 同一候选路径 P4

