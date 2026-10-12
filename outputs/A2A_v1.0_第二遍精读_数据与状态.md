# A2A Protocol Specification v1.0 第二遍精读：数据、状态与绑定

## 0. 阅读范围与证据层级

本笔记覆盖：

- 第3章：A2A Protocol Operations；
- 第4章：Protocol Data Model；
- 第5章：Protocol Binding Requirements and Interoperability；
- Protocol Definition（`a2a.proto`及其生成的JSON Schema）。

阅读时采用以下证据优先级：

1. `a2a.proto`：规范明确称其为数据对象和请求/响应消息的权威规范定义；
2. 规范正文中的MUST/SHOULD/MAY要求；
3. 规范示例；
4. 自动生成的JSON Schema：便于验证JSON，但属于非规范性产物。

官方来源：

- https://a2a-protocol.org/latest/specification/
- https://a2a-protocol.org/latest/definitions/
- https://github.com/a2aproject/A2A/blob/main/specification/a2a.proto

---

## 1. 阅读思考过程

### 1.1 先寻找协议的不变量，而不是先背字段

第一步不是逐个记录字段，而是回答四个问题：

1. 谁发起动作？——A2A Client调用A2A Server；
2. 什么对象承载交互？——`Message`；
3. 什么对象承载有状态工作？——`Task`；
4. 什么对象承载正式结果？——`Artifact`。

由此得到A2A的核心骨架：

```text
AgentCard描述“这个智能体能做什么、怎么调用”
Message描述“双方说了什么”
Task描述“服务器正在处理什么、处于什么状态”
Artifact描述“任务最终或增量产生了什么”
```

### 1.2 再区分控制面、交互面、结果面

- 控制面：`AgentCard`、`AgentInterface`、`AgentCapabilities`、安全方案和扩展声明；
- 交互面：`Message`、`Part`、`SendMessageRequest`；
- 执行状态面：`Task`、`TaskStatus`、`TaskState`；
- 结果面：`Artifact`；
- 更新传递面：`TaskStatusUpdateEvent`、`TaskArtifactUpdateEvent`、`StreamResponse`和推送配置。

这种分层有助于判断一个拟新增字段应放在哪里。例如：

- 资源需求属于意图负载，可放在结构化`Part.data`或扩展字段；
- 当前协商轮次属于协商状态，不宜混入普通自然语言文本；
- 最终资源承诺应作为可验证结果输出，不应只存在于瞬时状态消息中。

### 1.3 对每个对象检查四件事

对每个对象依次检查：

1. 谁创建；
2. 生命周期和唯一性范围；
3. 哪些字段必填；
4. 丢包、重传、重连后能否恢复。

这一检查揭示：`messageId`可辅助重复检测，但规范只说SendMessage **MAY**实现幂等；Task历史也不保证保存所有Message。因此，不能把A2A现有Message历史直接当成确定性协商日志。

### 1.4 对状态枚举区分“状态集合”和“状态机”

规范给出了9个`TaskState`枚举值，并区分工作态、中断态和终态；但是没有给出完整的“允许从状态X迁移到状态Y”的规范性迁移表。

因此下面的状态产出分成两层：

- 规范明确层：状态含义、终态/中断态分类、终态限制；
- 流程推导层：根据操作语义和示例绘制的典型迁移，不应误称为A2A强制状态机。

### 1.5 最后检查不同绑定是否真的等价

第5章要求JSON-RPC、gRPC、HTTP+JSON以及自定义绑定保持：

- 相同操作和能力；
- 语义等价的结果；
- 一致的错误语义；
- 等价的认证方式。

精读时不能只比较方法名，还要比较：请求/响应数据结构、流式事件顺序、错误映射、字段缺省语义和版本信息。

精读发现一个当前文档不一致点：

- 第5章和第11章正文把REST `SubscribeToTask`写成`POST /tasks/{id}:subscribe`；
- 权威`a2a.proto`中的HTTP annotation写成`GET /tasks/{id}:subscribe`。

实现和论文复现实验应固定具体版本/commit，并说明选择。若严格服从规范声明的证据优先级，应以`a2a.proto`为准，同时将正文不一致报告为规范问题。

---

## 2. 产出一：对象关系图

```mermaid
flowchart TB
    AC["AgentCard\n智能体能力与接入说明"]
    AI["AgentInterface\nURL + binding + version + tenant"]
    CAP["AgentCapabilities\nstreaming / push / extensions"]
    SK["AgentSkill\n能力描述与输入输出模式"]
    SEC["SecurityScheme / SecurityRequirement"]

    REQ["SendMessageRequest"]
    CFG["SendMessageConfiguration"]
    MSG["Message\n一次通信回合"]
    PART["Part\ntext | raw | url | data"]

    TASK["Task\n有状态工作单元"]
    STATUS["TaskStatus"]
    STATE["TaskState"]
    HIST["history: Message[]"]
    ART["Artifact\n任务输出"]

    RESP["SendMessageResponse\noneof: task | message"]
    STREAM["StreamResponse\noneof: task | message | statusUpdate | artifactUpdate"]
    SEVT["TaskStatusUpdateEvent"]
    AEVT["TaskArtifactUpdateEvent"]
    PUSH["TaskPushNotificationConfig"]

    AC -->|"1..*"| AI
    AC --> CAP
    AC -->|"1..*"| SK
    AC --> SEC

    REQ -->|"required"| MSG
    REQ -->|"optional"| CFG
    MSG -->|"1..*"| PART

    TASK -->|"required"| STATUS
    STATUS -->|"required"| STATE
    STATUS -->|"optional explanation/input request"| MSG
    TASK -->|"0..*"| HIST
    HIST --> MSG
    TASK -->|"0..*"| ART
    ART -->|"1..*"| PART

    RESP --> TASK
    RESP --> MSG
    STREAM --> TASK
    STREAM --> MSG
    STREAM --> SEVT
    STREAM --> AEVT
    SEVT --> STATUS
    AEVT --> ART
    PUSH -->|"associated by taskId"| TASK
```

### 2.1 核心对象职责与约束

| 对象 | 核心职责 | 必须记住的约束 |
|---|---|---|
| `AgentCard` | 描述身份、接口、能力、技能、输入输出类型和安全要求 | `supportedInterfaces`有顺序，第一项为首选；扩展和绑定由URI/名称声明 |
| `Message` | 客户端与服务器之间的一次通信回合 | `messageId`、`role`、至少一个`parts`必需；不是正式任务结果的主要载体 |
| `Part` | Message或Artifact的最小内容单元 | `text/raw/url/data`四者必须恰有一个；JSON中`raw`为Base64 |
| `Task` | A2A有状态工作的核心单元 | `id`由服务器为新Task生成；必须有当前`status` |
| `TaskStatus` | Task在某时刻的状态快照 | `state`必需；可附带Message和UTC时间戳 |
| `Artifact` | Task产生的正式结果 | `artifactId`在Task内唯一；必须至少包含一个Part |
| `SendMessageResponse` | 非流式SendMessage响应 | `task`和`message`二选一，不能同时出现 |
| `StreamResponse` | 流式/推送的统一事件包装 | `task/message/statusUpdate/artifactUpdate`四选一 |
| `TaskStatusUpdateEvent` | 传递Task状态变化 | 必须携带`taskId`、`contextId`和新`status` |
| `TaskArtifactUpdateEvent` | 传递Artifact增量 | `append`表示追加同一Artifact；`lastChunk`表示最后一块 |

### 2.2 三个最重要的对象边界

1. `Message`与`Artifact`：Message用于交流、澄清和状态说明；结果应放在Artifact。
2. `TaskStatus`与协商状态：TaskStatus描述服务器任务生命周期，不等价于提议、反提议、预留、提交、确认等协商状态。
3. `contextId`与`taskId`：Context可聚合多个相关Task；Task才是可查询、取消、订阅的工作资源。

---

## 3. 产出二：Task状态图

### 3.1 规范明确的状态分类

```mermaid
flowchart LR
    U["UNSPECIFIED\n未知/不确定"]

    subgraph ACTIVE["进行态"]
        S["SUBMITTED\n已提交并确认"]
        W["WORKING\n正在处理"]
    end

    subgraph INTERRUPTED["中断态，可继续"]
        I["INPUT_REQUIRED\n等待额外输入"]
        A["AUTH_REQUIRED\n等待额外授权"]
    end

    subgraph TERMINAL["终态，不再接受Task消息/订阅"]
        C["COMPLETED\n成功完成"]
        F["FAILED\n错误结束"]
        X["CANCELED\n取消结束"]
        R["REJECTED\n服务器拒绝执行"]
    end
```

### 3.2 根据规范操作语义推导的典型流程

> 注意：下图是规范语义和示例支持的“典型流程”，不是A2A给出的完整合法迁移表。

```mermaid
stateDiagram-v2
    [*] --> SUBMITTED: 服务器接受并确认Task
    [*] --> REJECTED: 初始阶段即可拒绝
    SUBMITTED --> WORKING: 开始处理

    WORKING --> INPUT_REQUIRED: 缺少输入
    INPUT_REQUIRED --> WORKING: Client发送补充Message

    WORKING --> AUTH_REQUIRED: 需要额外授权
    AUTH_REQUIRED --> WORKING: 获得并验证授权

    SUBMITTED --> CANCELED: 取消成功
    WORKING --> CANCELED: 取消成功
    INPUT_REQUIRED --> CANCELED: 取消成功
    AUTH_REQUIRED --> CANCELED: 取消成功

    SUBMITTED --> REJECTED: 决定不执行
    WORKING --> REJECTED: 后续判断不能或不愿执行

    SUBMITTED --> FAILED: 处理失败
    WORKING --> FAILED: 处理失败
    WORKING --> COMPLETED: 成功完成

    COMPLETED --> [*]
    FAILED --> [*]
    CANCELED --> [*]
    REJECTED --> [*]
```

### 3.3 状态语义表

| 状态 | 类别 | 含义 | 客户端下一步 |
|---|---|---|---|
| `TASK_STATE_UNSPECIFIED` | 异常/未知 | 状态未指定或不可确定 | 不应作为正常业务状态依赖；查询或错误处理 |
| `TASK_STATE_SUBMITTED` | 进行态 | Task已提交并得到确认 | 等待、轮询或订阅 |
| `TASK_STATE_WORKING` | 进行态 | 服务器正在处理 | 等待、轮询、订阅或尝试取消 |
| `TASK_STATE_INPUT_REQUIRED` | 中断态 | 需要客户端补充输入 | 使用相同`taskId`发送新Message |
| `TASK_STATE_AUTH_REQUIRED` | 中断态 | 需要额外授权 | 按服务器说明完成授权，再继续Task |
| `TASK_STATE_COMPLETED` | 终态 | 成功完成 | 读取并验证Artifact |
| `TASK_STATE_FAILED` | 终态 | 发生错误并结束 | 读取状态消息/错误信息，决定是否新建Task |
| `TASK_STATE_CANCELED` | 终态 | 在完成前被取消 | 不再向该Task发消息 |
| `TASK_STATE_REJECTED` | 终态 | 服务器决定不执行 | 读取拒绝原因，改写请求或选择其他Agent |

### 3.4 状态相关的规范性约束

- 终态为`COMPLETED/FAILED/CANCELED/REJECTED`；
- 中断态为`INPUT_REQUIRED/AUTH_REQUIRED`；
- 向终态Task继续发送Message应得到`UnsupportedOperationError`；
- 对终态Task调用`SubscribeToTask`应得到`UnsupportedOperationError`；
- Task流在进入终态时必须结束；正文对某些REST流还描述进入中断态时关闭；
- `CancelTask`只表示尝试取消，不保证成功；
- `REJECTED`可在初始创建时发生，也可在处理过程中发生。

### 3.5 对6G确定性协商的直接结论

A2A Task状态不足以表达资源协商，需要另设协商状态机，例如：

```text
PROPOSED → COUNTERED → TENTATIVELY_RESERVED
→ PREPARED → COMMITTED → CONFIRMED
或 → REJECTED / ABORTED / EXPIRED
```

Task可作为协商过程的外层容器，但不能仅靠`WORKING/COMPLETED`证明多个参与方已就同一资源版本达成一致。

---

## 4. 产出三：操作—输入—输出—错误矩阵

### 4.1 核心操作矩阵

| 抽象操作 | 主要输入 | 输出 | 操作特定错误 | 关键语义 |
|---|---|---|---|---|
| `SendMessage` | `SendMessageRequest{tenant?, message, configuration?, metadata?}` | `SendMessageResponse`：`Task`或`Message`二选一 | `ContentTypeNotSupportedError`；已有`taskId`不存在时`TaskNotFoundError`；向终态Task发送时`UnsupportedOperationError` | 可创建新Task，也可直接返回Message；`returnImmediately`控制阻塞/立即返回 |
| `SendStreamingMessage` | 与`SendMessage`相同 | 流式`StreamResponse`：先Task或单个Message，随后状态/Artifact事件 | 上述错误；不支持流式时`UnsupportedOperationError` | Message-only流只有一条Message；Task流以Task开头并以终态结束 |
| `GetTask` | `tenant?`、`id`、`historyLength?` | 当前`Task` | `TaskNotFoundError` | 用于轮询、断线后获取快照、推送后获取最终状态 |
| `ListTasks` | `contextId?`、`status?`、分页、历史长度、更新时间过滤、`includeArtifacts?` | `tasks[]`、`nextPageToken`、`pageSize`、`totalSize` | 无操作特定错误 | 只返回当前主体可见Task；按状态时间倒序；游标分页 |
| `CancelTask` | `tenant?`、`id`、`metadata?` | 更新后的`Task` | `TaskNotCancelableError`；`TaskNotFoundError` | 取消是尝试，不承诺一定成功；操作幂等 |
| `SubscribeToTask` | `tenant?`、`id` | 流式`StreamResponse`，第一条必须是当前Task快照 | 不支持流式/Task为终态时`UnsupportedOperationError`；`TaskNotFoundError` | 第一条快照用于缩小Get与Subscribe之间的信息缺口 |
| `CreateTaskPushNotificationConfig` | `url`必需；`tenant/id/taskId/token/authentication`可选或按上下文填充 | 创建后的推送配置 | `PushNotificationNotSupportedError`；`TaskNotFoundError` | 为Task建立Webhook；配置持续到Task结束或显式删除 |
| `GetTaskPushNotificationConfig` | `tenant?`、`taskId`、配置`id` | 指定推送配置 | `PushNotificationNotSupportedError`；`TaskNotFoundError`（正文也用于配置不存在） | 查询单个配置 |
| `ListTaskPushNotificationConfigs` | `tenant?`、`taskId`、分页参数 | `configs[]`、`nextPageToken` | `PushNotificationNotSupportedError`；`TaskNotFoundError` | 获取Task的活动推送配置 |
| `DeleteTaskPushNotificationConfig` | `tenant?`、`taskId`、配置`id` | 空响应/删除确认 | `PushNotificationNotSupportedError`；`TaskNotFoundError` | 删除是幂等操作 |
| `GetExtendedAgentCard` | `tenant?`，并按公开Card要求认证 | 扩展`AgentCard` | `UnsupportedOperationError`；`ExtendedAgentCardNotConfiguredError` | 仅在能力声明支持时可调用；结果可能随权限而不同 |

所有操作还可能出现通用错误：认证失败、授权不足、参数验证错误、资源不可见、系统错误、版本不支持和必需扩展不受支持等。

### 4.2 `SendMessageConfiguration`必须记住

| 字段 | 含义 |
|---|---|
| `acceptedOutputModes` | 客户端可接受的输出MIME类型 |
| `taskPushNotificationConfig` | 创建Task时一并设置推送配置 |
| `historyLength` | 返回Task时最多附带多少条最近历史；0表示请求不返回历史 |
| `returnImmediately` | `true`：创建后立即返回；默认`false`：等待到终态或中断态 |

### 4.3 绑定映射矩阵

| 抽象操作 | JSON-RPC | gRPC | HTTP+JSON正文映射 |
|---|---|---|---|
| Send Message | `SendMessage` | `SendMessage` | `POST /message:send` |
| Send Streaming Message | `SendStreamingMessage` | `SendStreamingMessage` | `POST /message:stream` |
| Get Task | `GetTask` | `GetTask` | `GET /tasks/{id}` |
| List Tasks | `ListTasks` | `ListTasks` | `GET /tasks` |
| Cancel Task | `CancelTask` | `CancelTask` | `POST /tasks/{id}:cancel` |
| Subscribe To Task | `SubscribeToTask` | `SubscribeToTask` | 正文：`POST /tasks/{id}:subscribe`；权威proto annotation：`GET /tasks/{id}:subscribe` |
| Create Push Config | `CreateTaskPushNotificationConfig` | 同名 | `POST /tasks/{id}/pushNotificationConfigs` |
| Get Push Config | `GetTaskPushNotificationConfig` | 同名 | `GET /tasks/{id}/pushNotificationConfigs/{configId}` |
| List Push Configs | `ListTaskPushNotificationConfigs` | 同名 | `GET /tasks/{id}/pushNotificationConfigs` |
| Delete Push Config | `DeleteTaskPushNotificationConfig` | 同名 | `DELETE /tasks/{id}/pushNotificationConfigs/{configId}` |
| Get Extended Agent Card | `GetExtendedAgentCard` | 同名 | `GET /extendedAgentCard` |

### 4.4 错误跨绑定映射

| A2A错误 | JSON-RPC | gRPC | HTTP |
|---|---:|---|---|
| `TaskNotFoundError` | -32001 | `NOT_FOUND` | 404 |
| `TaskNotCancelableError` | -32002 | `FAILED_PRECONDITION` | 400 |
| `PushNotificationNotSupportedError` | -32003 | `FAILED_PRECONDITION` | 400 |
| `UnsupportedOperationError` | -32004 | `FAILED_PRECONDITION` | 400 |
| `ContentTypeNotSupportedError` | -32005 | `INVALID_ARGUMENT` | 400 |
| `InvalidAgentResponseError` | -32006 | `INTERNAL` | 500 |
| `ExtendedAgentCardNotConfiguredError` | -32007 | `FAILED_PRECONDITION` | 400 |
| `ExtensionSupportRequiredError` | -32008 | `FAILED_PRECONDITION` | 400 |
| `VersionNotSupportedError` | -32009 | `FAILED_PRECONDITION` | 400 |

### 4.5 绑定等价性真正要求保留什么

自定义6G无线绑定不能只保留相似的方法名，至少要保持：

1. 相同抽象操作；
2. Task/Message/Artifact等价数据结构；
3. 相同状态含义和终态行为；
4. 相同错误语义，并给出无线绑定的错误码映射；
5. 等价认证能力；
6. 流式事件的生成顺序；
7. JSON字段的camelCase、枚举字符串、UTC时间戳和缺省/缺失语义。

---

## 5. 产出四：ID语义表

| 标识符 | 所属对象/层次 | 谁创建 | 唯一性或作用域 | 语义及不可混淆点 |
|---|---|---|---|---|
| `Message.messageId` | 业务消息 | 消息创建者；客户端消息由Client创建，服务器消息由Server创建 | 规范称消息唯一标识，但未细化全局范围 | 标识“一条Message”；服务器可用它检测重传，但A2A只规定SendMessage **MAY**幂等 |
| `Task.id` / `taskId` | Task资源 | 新Task由服务器生成 | 应唯一标识该服务器可访问范围内的Task | 查询、取消、订阅、继续多轮Task时使用；不是Message ID |
| `Task.contextId` / `Message.contextId` | 会话/上下文集合 | 通常由服务器创建或根据现有上下文沿用 | 一个Context可包含多个Task和Message | 用于关联一组交互；不是可执行工作的资源ID |
| `Message.referenceTaskIds[]` | 跨Task引用 | Message创建者 | 每个值引用已有Task | 仅提供附加上下文引用，不代表当前Message属于这些Task |
| `Artifact.artifactId` | Task输出 | 服务器/产出Agent | **在同一Task内唯一** | 流式追加时，相同ID配合`append=true`表示同一Artifact的后续内容 |
| `TaskStatusUpdateEvent.taskId` | 状态事件关联 | 服务器 | 引用所属Task | 使事件可与Task状态机对应；事件同时必须带`contextId` |
| `TaskArtifactUpdateEvent.taskId` | Artifact事件关联 | 服务器 | 引用所属Task | 与`artifact.artifactId`共同定位“哪个Task的哪个输出” |
| `TaskPushNotificationConfig.id` | 推送配置 | 通常由服务器分配/确认 | Task或服务器范围内的配置资源ID | 用于查询和删除配置，不是Task ID |
| `TaskPushNotificationConfig.taskId` | 推送配置父资源 | 服务器绑定/客户端指定上下文 | 引用父Task | 说明通知针对哪个Task |
| `TaskPushNotificationConfig.token` | 通知校验/关联值 | 客户端或配置方 | Task或会话范围，规范未规定格式 | 不应当作访问令牌或Task ID；具体安全语义需实现定义 |
| `AgentSkill.id` | AgentCard技能 | Agent提供方 | AgentCard内部/提供方定义 | 描述技能，不自动等于协议操作名，也不直接出现在Task状态中 |
| `AgentInterface.tenant` | 路由选择 | Server/AgentCard提供方 | 服务器解释的opaque值 | 如果接口设置了tenant，请求必须携带相同值；它不是Agent身份ID |
| JSON-RPC `id` | 传输请求关联 | JSON-RPC调用方 | 一个JSON-RPC会话/调用关联范围 | 只关联请求与响应；不能替代`messageId`或`taskId` |
| `pageToken` / `nextPageToken` | 分页游标 | 服务器 | 对特定查询和分页过程有效 | opaque游标，不是稳定对象ID，不应自行解析 |
| JWS `kid` | 签名密钥选择 | 签名方 | 签名/密钥基础设施范围 | 用于定位验证密钥；不是Agent、Task或Message身份 |

### 5.1 ID之间的典型关系

```mermaid
flowchart TB
    CTX["contextId = ctx-1"]
    T1["taskId = task-1"]
    T2["taskId = task-2"]
    M1["messageId = msg-1"]
    M2["messageId = msg-2"]
    A1["artifactId = art-1\n仅需在task-1内唯一"]
    REF["referenceTaskIds = [task-2]"]

    CTX --> T1
    CTX --> T2
    T1 --> M1
    T1 --> M2
    T1 --> A1
    M2 --> REF
    REF -."引用而非归属".-> T2
```

### 5.2 对6G协商还缺少的ID

建议不要过载A2A现有ID，而是定义：

| 新ID | 用途 |
|---|---|
| `intentId` | 跨Task表示同一个业务意图 |
| `negotiationId` | 标识一次协商实例 |
| `proposalId` | 标识某一版本的提议/反提议 |
| `round`或`roundId` | 表示有限轮次，支持丢包恢复和乱序判断 |
| `reservationId` | 标识暂态资源预留 |
| `commitId` | 标识最终提交决定，使参与方验证同一决定 |
| `participantId` | 明确协商参与者身份，不能用tenant代替 |

---

## 6. Protocol Definition必须记住的设计方法

### 6.1 Proto-first

- `a2a.proto`是权威数据和服务定义；
- SDK、Schema等派生形式应从proto重新生成，不应手改；
- 对你的协议研究可采用同样方法：先定义抽象数据模型和操作，再生成JSON Schema/OpenAPI/SDK。

### 6.2 `oneof`表达互斥联合

- `Part.content = text | raw | url | data`；
- `SendMessageResponse.payload = task | message`；
- `StreamResponse.payload = task | message | statusUpdate | artifactUpdate`；
- `SecurityScheme.scheme`也是互斥联合。

这比增加冗余`type`/`kind`字段更不容易产生“类型标签与实际字段冲突”。A2A v1.0的JSON表示也利用成员名作为判别符。

### 6.3 JSON序列化规则

- Proto字段用`snake_case`，JSON字段必须用`camelCase`；
- 枚举在JSON中使用完整字符串名，如`TASK_STATE_WORKING`；
- 时间戳使用UTC ISO 8601并以`Z`结尾；
- 必填数组至少包含一个元素；
- “字段缺失”和“字段显式设置为默认值”可能语义不同，尤其会影响签名规范化；
- 未识别字段应被忽略，以便前向兼容。

---

## 7. 从第二遍精读得到的研究缺口

| A2A已有能力 | 第一阶段6G协商仍缺少什么 |
|---|---|
| Task有终态和中断态 | 没有完整合法迁移关系、轮次界限和状态转移守卫条件 |
| `messageId`可用于重复检测 | 没有强制幂等、去重窗口、确认序号、重传上限 |
| 流式事件要求按生成顺序传递 | 没有事件序号、缺口检测、可证明的断线重放机制 |
| GetTask可恢复当前快照 | 当前快照不能证明所有参与者对结果一致提交 |
| Artifact承载结果 | 没有资源版本、预留凭证、提交证书和参与者确认集合 |
| `INPUT_REQUIRED`支持多轮交互 | 没有限定最大轮数、最大消息开销和截止时间 |
| `REJECTED`可确定拒绝Task | 没有规定到期自动拒绝、拒绝证据及资源释放语义 |
| 多绑定要求功能等价 | 可作为设计6G无线自定义绑定的兼容性基础，但需要新增时延/丢包模型 |
| Message/Artifact可声明扩展URI | 可承载6G协商扩展，但核心协商状态不能只藏在自由格式metadata里 |
| Agent Card声明能力 | 尚无可比较的动态资源可用性、资源新鲜度和保障等级模型 |

最重要的科学判断是：

> A2A提供“单个服务器所管理Task的互操作生命周期”，但没有提供“不可靠网络中多个智能体对同一资源决定达成一致”的协议语义。

因此第一阶段工作不应重写整个A2A，而应把它作为兼容外壳，并增加：

1. 资源意图和资源能力Schema；
2. 独立的协商状态机；
3. 有限轮次、绝对截止时间和超时拒绝规则；
4. 序号、确认、去重、有限重传和恢复规则；
5. 预留—提交—确认机制；
6. 可签名的决定摘要和参与者确认集合；
7. 到A2A Task/Message/Artifact及各绑定的明确映射。

---

## 8. 第二遍结束后应能脱口而出的结论

1. A2A的权威数据定义是`a2a.proto`，不是示例JSON。
2. `SendMessageResponse`只能是Task或Message之一。
3. Message用于交互，Artifact用于正式Task输出。
4. Task是服务器管理的有状态工作单元，`taskId`由服务器生成。
5. `contextId`聚合相关交互，不等于`taskId`。
6. `messageId`由消息创建者生成，可能用于去重，但不是强制Exactly-once保证。
7. 四个终态是`COMPLETED/FAILED/CANCELED/REJECTED`。
8. 两个中断态是`INPUT_REQUIRED/AUTH_REQUIRED`。
9. A2A枚举了状态，但没有定义完整规范性状态转移矩阵。
10. 多绑定的关键是语义、错误和认证等价，不是仅仅字段长得相似。
11. 流式事件第一条是Task快照，但断线后的全部Message并不保证可恢复。
12. A2A Task状态不是多智能体资源协商状态，也不能证明分布式一致提交。

