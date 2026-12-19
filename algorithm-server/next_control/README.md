# 下步控制服务

独立 HTTP 服务，接收当前钻头状态、钻时参数、钻进模式、螺杆规格/弯角、可选地层产状及工程师给出的预测窗口分段，校验井段并返回待确认的下步控制和窗口方案。当前版本为输入/方案契约和独立部署骨架，不调用已有预测、再规划任务，不进行现场设备下发；模式响应尚未用 F-51 现场操作记录标定。

## 本地启动

```bash
cd algorithm-server
python -m pip install -r next_control/requirements.txt
uvicorn next_control.app:app --host 127.0.0.1 --port 8022
```

健康检查：`GET /health`。规划接口：`POST /api/next-control/plan`。可单独构建部署：

```bash
docker build -f next_control/Dockerfile -t drilling-next-control .
docker run --rm -p 8022:8022 drilling-next-control
```

请求字段见 `app.py` 中 `ControlRequest`、`DrillingParameters`、`Motor` 与 `Segment`。设置 `NEXT_CONTROL_ALLOWED_ORIGINS` 可指定逗号分隔的前端源站，默认允许本机 Vite 的 `localhost:5173` 和 `127.0.0.1:5173`。每次响应首段作为下一动作建议；工程师确认后，由调用方记录执行回执，后续预测周期应以新到达的钻头状态和回执重新生成方案。
