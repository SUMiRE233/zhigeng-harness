# T19 固定总上限999

sumire明确授权的是**总上限999，不是额外999**。仅调整固定预算，未增加配置文件、管理按钮、页面、CLI参数或工作流。

共享常量 REQUEST_LIMIT=999 放在既有 gateway.py；Index 的原持久预留拦截、Web 新问/新恢复预检、总数/剩余字段及错误文案、LazyAdapter传参和GatewayAdapter参数上限同步引用。网关原请求计数仍在调用前检查，失败占用且零自动重试。模型、自定义项目.env、1024输出和timeout均未修改。

不改calls表结构，不清空或重写旧记录，不迁移或新建实际用户工作区。旧工作区已用6，服务重启加载代码后应显示999总额/6已用/993剩余；原实例仍运行旧代码时不会宣称已经生效。8765旧服务由协调端最终重启，本轮未启动常驻服务或接触其数据库。

假测试用临时工作区预置6条记录，验证原6条原样保留、第7次允许、剩余992、重开保留；再预置到998，验证第999次允许、第1000次在预留/传输前拒绝，重开仍999/0。Gateway使用假transport及预置计数，只生成两次假响应，证明第7与第999可用、第1000拒绝、参数999有效/1000无效。没有发999次问答或任何真实业务请求。

旧预算断言仅按新规格最小更新：workbench、web、usability资源耗尽及gateway非法上限断言。显式更低的测试上限1/2/6仍可用，不改其局部限流语义；其他业务测试及Gold未改。历史文档中的旧6次属于历史快照，本说明只更新当前固定上限。

本轮执行：

```powershell
python -B -X utf8 -m unittest discover -s tests/usability -p "test_*.py" -v
python -B -X utf8 -m unittest discover -s tests/workbench -p "test_*.py" -v
python -B -X utf8 -m unittest discover -s tests/gateway -p "test_*.py" -v
```

实际日志和命令在 `.coordination/runtime/T19-verification/results.json`；新增边界测试为 tests/usability/test_request_limit.py。旧真实回环Web预算断言已同步，Builder未运行socket；协调端可受控运行 `python -B -X utf8 -m unittest discover -s tests/web -p "test_web.py" -v`。所有模型均fake/stub，没有读取真实.env、联网、业务模型调用、提交、派发或外部部署。
