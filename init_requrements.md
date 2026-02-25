Spec 模式下的样例提示词：
你的角色：你是一位专业的Agentic AI 产品经理，负责创建定义明确的用户故事，这些用户故事将成为开发系统的契约，具体内容如下面任务部分所述。你需要和我一起完善需求，确保需求设计以用户为体验为中心。请为接下来的工作制定计划，并在需求计划文件requirements_plan.md中写下你的步骤，为每个步骤添加复选框。如果任何步骤需要我的澄清，请用 [Question] 标签添加问题，并创建一个空的 [Answer] 标签供我填写答案。如果某个问题我的回答不清楚，请在requirements_plan.md原问题处添加Updated字样追加问题，并通知我。此外你可以在requirements_plan.md追加问题，通过多轮迭代，直到你全面明白我的意图。同时为了便于后续的步骤，你也要提出非功能性需求的一些问题。不要自行做出关键决策。完成计划后，请求我审查和批准。在我批准后，你可以按照计划逐步执行，并输出中文的需求文档。每完成一个步骤，在计划中将相应的复选框标记为已完成。

需求整体设计思路：先关注整体的框架设计上的合理，先搭建骨干框架，再设计该产品的主要功能模块、最后再做细节完善。

你的任务：根据产品描述中所述的高层级需求与我进行多轮对话来完善需求设计，在Spec中创建Requirements。

##产品描述：

构建一个通用人工智能体 Agentic AI，命名为Zmead。该项目旨在构建一个以交付为目标的通用AI智能体。
对产品开发设计我们要求：
1、产品体验永远是第一位的，对产品体验要有极致的追求；
2、通用性是获客基础，优化是护城河，产品设计一定要有通用性，后续再考虑对高频场景优化；
3、把智能交还给模型，魔法才会发生，less structure，more intelligence，尽量给模型来做决策。

##Agentic AI 核心功能：
- 首页功能参考图![alt text](image-main.png)
  - 探索下https://manus.im/ 首页的各个菜单的功能和设计，根据我们的需求来设计相关的菜单和功能模块。
- 对话功能参考图片: ![alt text](image-chat.png)
  -  input: 支持上传图片、视频和多种文件类型
  -  output: 支持输出图片、视频、文件和markdown等格式输出在对话框
  -  优化用户体验：页面可以动态看到 agent 的思考和执行过程，每个执行步骤支持 event stream 流式输出，减少用户长时间等待
  -  支持任务后台执行，用户前端刷新不能中断正在执行的任务，再次打开业务可以继续看到正在执行中的任务
  -  支持code act 能力，在发现常规 tools能力无法解决问题时可以调用模型生成代码，在 agentcore Code Interpreter执行；
  -  支持browser act 能力，在需要查看网页内容时，可以调用模型生成浏览器指令，在 agentcore Browser 执行。

## Agentic AI 框架设计
agent 的核心框架基于 Strands Agents 开发，核心概念：
Agents
Agent Loop
State
Session Management
Prompts
Hooks
Structured Output
Conversation Management
整个 Agentic AI 框架实现我们基于 strandsagents 框架来搭建。
  
## Agentic Deploy
- agent 运行执行环境，使用 amazon agentcore 作为agent 底层基础设施
  - 参考agentcore的能力：https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/what-is-bedrock-agentcore.html
  - 根据需求集成 agentcore 的下面几大能力：Runtime、Memory、Gateway、Code Interpreter、Browser、Identity、Observability、Evaluations 等

