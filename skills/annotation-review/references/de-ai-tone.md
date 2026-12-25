# 去 AI 味：备注怎么写得不像机器

> `remarks.md` 讲备注**要写什么**（依据在哪儿、影响是什么）。这一篇讲**怎么写得不像机器写的**。
> 只针对 100–300 字的中文标注备注，不适用于长文、公众号、评论。

**已有的规范不在这里重复**：三段式、标签单独列、不用"§x.x"指代位置、不用"你/我/他/她/它"、
不写核对过程、两边一律叫"左边""右边"、七条备注不要一个句式——见 `remarks.md` 第五节。
这里只补**现有规范没覆盖的部分**，以及把已有的几条落成能照做的动作。

**一条底线**：改写只改表达，不改事实、不改立场、不改程度、不改语气。"略有不足"不能改成"完全错误"，
"可以考虑"不能改成"强烈建议"。改完的事实必须和产物里能对上。

---

## 一、一眼能认出来的六种 AI 腔

| 病 | 反例（像备注的短句） | 改法 |
| --- | --- | --- |
| 翻案腔 | 左边不是内容更差，而是排版没跟着正文改。 | 左边排版没跟着正文改。 |
| 骨架连接词 | 首先是排版问题，其次是公式引用，最后是数值不一致。 | 排版没跟上，公式引用缺了编号，数值对不上。 |
| 条末升华 | 整体来看，左边的产物更符合实际使用需求。 | 删掉这句；换成后果：左边的单位名和原文一致，核对时不用来回对。 |
| 抽象主语 | 左边存在明显的信息缺失。 | 左边漏掉了单位。 |
| 三件套排比 | 左边更完整、更清晰，也更方便核对。 | 只留两项：左边更完整，也方便核对。 |
| 同义轮换 | 左边对模型输出的处理更细致，右边对产物的处理更粗糙。 | 统一叫"产物"：左边对产物的处理更细致，右边更粗糙。 |

这六条是外部实测里最靠前的信号，后面几节逐条展开。

---

## 二、句式层：四种最容易照抄的模板

### 2.1 翻案腔：先否定再肯定

"不是 X，而是 Y"是 AI 最强的单项信号。同一个动作换任何字面都要改：

| 家族 | 写法 |
| --- | --- |
| 否定式 | 不是 X，而是 Y；并非 X，而是 Y |
| 取舍式 | 与其说 X，不如说 Y；说到底 X 不重要，重要的是 Y |
| 表里式 | 表面看到的是 X，真正起作用的是 Y；看似 X，实则 Y |

**改法**：删掉否定铺垫，直接写判断。要保留对比，就把对比压成一个事实：

- ❌ 左边的不足不在排版，而在材料用错。
- ✅ 左边把材料里没给的"华东仓"写进了结论。

### 2.2 骨架连接词：段首的路标

首先 / 其次 / 最后 / 综上所述 / 由此可见 / 值得注意的是 / 总的来说 / 一言以蔽之 /
此外 / 然而 / 因此 / 与此同时 / 众所周知 / 从整体来看 / 换句话说 / 说白了 / 不难看出

**改法**：删掉路标词，直接进内容。要顺序就用内容本身交代顺序：

- ❌ 此外，左边的配色比右边统一。
- ✅ 左边的配色也比右边统一。

> 例外：**"最后"不要当路标删。** "最后一页排版乱"里的"最后"是位置，不是骨架。
> 同理，"首先想到"也是正常说法。判断方法：这个词后面跟的是"是/是……的问题"这类
> 列举项，还是一个具体内容？跟内容就走，跟列举就删。

### 2.3 条末升华：最后一句往上飘

整体来看 / 由此可见 / 这说明 / 这意味着 / 具有重要意义 / 彰显了 / 充分体现了 /
体现了……的价值 / 不难看出 / 综上所述 / 这才是真正可用的产物

**改法**：升华句一律换成**后果**。升华说"更好"，后果说"用户会怎样"：

- ❌ 整体来看，左边的产物更符合实际使用需求。
- ✅ 左边的单位名和原文一致，核对时不用来回对。

> 判据：**把最后一句删掉，信息有没有变少？** 没变少就说明它是空的，删掉。
> 反过来，如果删掉会丢掉一个具体后果，那本来就该写后果。

### 2.4 三件套排比：凑够三样

"更完整、更清晰、更方便核对"这类三件同义空转要砍到一件；"既…又…还""不仅…而且…更"同族。
一条备注里平级例子超过三个也要拆：只留最能定性的一项，或概括成一句。

- ❌ 左边在配色、字号、留白上都有改进，右边这三项都没动。
- ✅ 左边配色和字号统一了，留白没动；右边三项都没动。

**改法**：先问"这三样是不是同一件事"，是就砍到一件。

---

## 三、词层：把评价词换成可核对的东西

### 3.1 程度副词与虚化限定

删：非常 / 十分 / 极其 / 明显 / 相对 / 较为 / 一定程度的 / 某种程度上 / 在某种意义上 /
微微 / 淡淡 / 缓缓 / 略显 / 稍稍 / 略 / 可能 / 或许

**改法**：副词后面那个形容词本身就站不住，"明显更完整"里的"完整"没有证据，
补上具体项比删副词更管用：

- ❌ 左边明显比右边更完整，也更值得参考。
- ✅ 左边比右边完整。

> 注意：**不是所有限定词都要删。** "可能""大概"出现在你真的不确定时是准确的；
> 要删的是"用不上的限定词"（句子已经给了确定结论，还挂着"可能"）。

### 3.2 抽象名词当主语 + 空心动词

"存在 / 具有 / 实现了 / 进行了 / 开展了 / 作出了 / 予以 + 抽象名词"是翻译腔重灾区。
换成具体动作：名词当主语时，补出是谁做了什么。

- ❌ 左边存在明显的信息缺失。 → ✅ 左边漏掉了单位。
- ❌ 对第 3 段进行了详细的分析。 → ✅ 第 3 段分析得很细。
- ❌ 左边方案在信息组织上更具优势。 → ✅ 左边按报价、交期、质保三列做表，右边写成连续段落。

同样要删的：副词"地"（"有效地给出结论" → "给了结论"）、"了"字成串
（"结合了……""融入了……"）、"……之一"、"存在"替"有"、"……们"（"两边都"之后一律多余）。

### 3.3 官话与黑话

至关重要 / 关键 / 核心 / 有助于 / 具有重要意义 / 充分体现了 / 彰显了 / 赋能 / 抓手 /
打通 / 对齐 / 闭环 / 底层逻辑 / 颗粒度 / 格局 / 生态 / 痛点 / 刚需 / 跑通

**改法**：这类词后面跟着的东西才是信息，把那部分留下，前面全删。

### 3.4 模糊归因与借权威

一般认为 / 研究表明 / 数据显示 / 业内普遍认为 / 专家认为 / 观察者指出 / 有研究显示 /
众所周知

**改法**：说不出是哪份来源就删掉，直接给依据。

- ❌ 一般认为右边的推理更完整。
- ✅ 右边的每一步都带单位，量纲也对。

> 例外：产物本身就是研究报告时，"表 1 显示"是**在引产物**，不是借权威，可以写。
> 判据：说完这句之后有没有跟着具体来源？有就留，没有就删。

### 3.5 同一个东西别换着名字叫

"产物 / 输出 / 结果 / 回答 / 模型产出 / 内容"轮着来是 AI 味；真人反而反复用同一个词。
一份备注里统一叫"产物"（两边都是产物时，统一叫"左边""右边"就够了）。

### 3.6 形容词一律换成可核对的具体项

更专业 / 更清晰 / 更糟糕 / 更完整 / 更规范 / 更有条理 / 更严谨 / 更美观 —— 这些是 AI 的拐杖。

**改法**：把形容词换成它的所指：

- ❌ 左边的表达更专业。
- ✅ 左边的术语跟原文一致，只是把单位名改了。

### 3.7 "的"字链与四字词堆

- "的"字不连用超过两个：长定语拆开，或改成"先说事实、后缀修饰"。
  ❌ 左边对材料中给出的那个带有异常标注的图例的处理。 → ✅ 左边把带异常标注的图例也照抄进正文了。
- 四字词不成堆：同一份备注里"逻辑清晰、表达准确、结论可靠"这种三连四字格要拆到两个以内。
  ❌ 左边的答案逻辑清晰、表达准确、结论可靠。 → ✅ 左边的三个条件都用上了，原文里的量词也对上了。

### 3.8 不写"从 X 到 Y"的虚假范围

X、Y 之间没有递进关系时，这句话是空的。

- ❌ 右边从格式规范到内容结论都更规范。
- ✅ 右边格式没问题，结论却跟材料对不上。

> 真实的范围（"从表 1 到表 5"）可以写。

---

## 四、标点与节奏

### 4.1 破折号不做解释补充

中文的破折号是英文 em-dash 的直接迁移，是模型指纹之一。一条备注里出现两个以上，
或者破折号后面跟的是解释而不是新事实，都改掉：

- ❌ 右边的答案——尤其是最后一条——明显在回避计算过程。
- ✅ 右边的答案在回避计算过程，最后一条最明显。

### 4.2 分号、顿号不连挂

一句话里连挂两个分号、或者挂三个以上顿号，都拆开。并列超过两项时打散句法：

- ❌ 左边更严谨、更有条理；右边更快、更全面。
- ✅ 左边更严谨；右边更快，但结论跟材料对不上。

### 4.3 长短交替：一条备注里只留一个长句

"句式打散"落到动作上是这样的：**一条备注最多一个长句，其余用短句。**

- ❌ 七条备注每条都在 60–80 字，每条三句，每句一样长。
- ✅ 让长度拉开：最短的一条 20 字（"右边的数值全错。"），最长的一条 150 字左右。

具体做法：

1. 先写完，再数一句：超过 40 字的句子标出来，一条备注里最多留一句。
2. 其余句子砍到 20 字以内；能删的修饰词先删（"非常""相对""比较""明显的"）。
3. 一条备注只留一个长句，短句放在长句后面收尾，不要每句都长。

### 4.4 相邻句不要同一副骨架

段内相邻两句分句数一样、逗号位置一样、成分顺序一样，就是同构。改其中一句：

- ❌ 左边引用准确。右边引用准确。
- ✅ 左边引用准确，右边的引用把年份写成了数量。

### 4.5 标点稀缺本身也是 AI 味

把破折号删掉却换成"一逗到底"更糟。一条备注至少要有两个句号。

### 4.6 解释癖与越位感

- 不解释读者自己会看出来的：这说明 / 这意味着 / 由此可见可见。
  ❌ 这说明右边的模型并没有真正理解题意。 → ✅ 右边把题干里的"3 月"当成了数量 3。
- 不替读者预设误解：很多人以为 / 问题不在 A 而在 B / 你可能会觉得。
  ❌ 很多人以为左边更好，其实右边的答案在数值核对上更稳。 → ✅ 右边的答案在数值核对上更稳。
- 不做导读：接下来从……来看 / 下面分几点说 / 从整体来看。
- 每条备注第一句直接给观察，不做预告、不做铺垫。

---

## 五、够用就停：别把备注逼成流水账

`remarks.md` 第二节说"合格备注的特征：有名词、有数字、有位置、有后果"。这是**下限提示，不是四条都要凑齐的清单**。
四条全齐会写成流水账，而且越凑越像 AI。

**口径**：位置与后果不必每条都凑。一条备注里挑够用的那几项：

| 想说的 | 够用的写法 |
| --- | --- |
| 只是一处措辞问题 | 写清是哪一处、错在哪，不用凑后果 |
| 只是一处好看不好看 | 写清位置和具体差异，不用凑数字 |
| 影响很直接 | 位置 + 后果两句就够，不用再补数字 |
| 数字本身就是关键 | 数字 + 它对不上的地方，不必再补位置 |

**判据**：一条备注只回答"这一处有什么问题"或"这一处做对了什么"，
外加一句"用起来会怎样"——**能加就加，不加也不扣分**。

> 别为了凑齐四要素去翻产物找数字。凑出来的数字是编的，比缺一个要素更糟。

---

## 六、平局两边不要同一副骨架

判平局时，两条备注最容易写成左右对称：同样的句数、同样的长度、同样的开头、同样的收尾。

**检查法（两分钟）**：把两条备注并排读一遍，只看"形"不看"意"：

1. **长度**：两边的字数差不超过 5 字 → 骨架雷同。
2. **句数**：两边的句数相同，且每句长度也接近 → 骨架雷同。
3. **开头**：两边的第一句开头结构一样（都是"左边…" / 都是"…" / 都是动词开头）→ 骨架雷同。
4. **标点**：两边的句号位置一一对应 → 骨架雷同。

**改法**：让一边先给事实、另一边先给后果；让一边用短句收尾、另一边用具体事实收尾。
两边讲的是同一件事也不要写成同一副骨架。

> 常见毛病：左边写"缺了什么"，右边写"多了什么"，各一句、字数一样、都是"XX 的地方没做"。
> 正确写法：左边写清楚缺的那处怎么读不懂，右边写清楚多的那处会让人读错什么。

---

## 七、标注场景特有的几条

这几条跟语言风格无关，是标注本身的规矩，写备注时最容易忘。

| 规矩 | 反例 | 为什么不行 | 改法 |
| --- | --- | --- | --- |
| **不重判胜负** | 左边依据缺失，属于信息呈现不完整。 | 标签栏已经写了"缺依据"，备注再写一遍等于同一个判断数两次 | 直接写观察和后果：左边只给了结论，没写每一步怎么算的，读者没法核对 |
| **不复述标签名** | 左边依据缺失（标签：证据不足/过度断言） | 标签会跟着备注复制到别处 | 标签只留在标签栏，备注只写现象 |
| **每条能独立看懂** | 同上，左边这段也有同样的问题。 | 左右是两个独立文本框，"同上""前面说的"没人接得上 | 把被指的对象写全：左边第三段也把年份写成了数量 |
| **不用"更长/更全面"当理由** | 右边的回答更详细，覆盖更全面。 | 长度不是证据 | 换成具体增量：右边多给了三种排期方案和对应的成本区间，左边只给了排期表 |
| **只评产物，不猜动机** | 右边明显是敷衍作答，压根没认真读材料。 | 猜动机没法核对，也没法复核 | 换成可观察的事实：右边通篇只给了结论，没有一处引用材料里的原始数据 |
| **写优点也要指到位置** | 右边这份做得比较好。 | 没有位置的优点等于没写 | 右边每张表都标了数据来源和统计口径，核对时不用回头问 |
| **一次只说一个决定性问题** | 左边排版乱、数据错、结论也弱。 | 毛病列成清单，复核不知道哪条决定胜负 | 只留最要命的一条：左边的年份写错了，表格里的合计跟着算错 |
| **说清这是哪一类问题** | 左边把年份写错了。 | 写错、漏了、说法不同、风格偏好，处理方式完全不同 | 左边把 2023 年的数据用在了 2022 年的段落里，数值本身没错，是年份标错 |
| **备注是判断依据，不是修改要求** | 建议在表格上方加一行合计。 | 派活的写法会让备注变成留言箱 | 改成影响描述：表格里没有合计行，读者得自己逐列加，汇报时要再核一遍数 |

---

## 八、空话词表（扩）

命中这些词，又没有具体指向（数字、引号、位置），就是空话。脚本按这个表报警告。

| 类别 | 词 |
| --- | --- |
| 比较级空转 | 更清晰、更专业、更规范、更完整、更准确、更简洁、更美观、更全面、更有条理、更严谨、更细致、更成熟、更到位、更有深度、更实用、更稳定、更流畅、更丰富、更好、更优 |
| 结论式空转 | 很好、不错、优秀、无误、核对无误、没有明显问题、整体不错、中规中矩、规中矩、基本合格、大致、还算、值得肯定、有目共睹、值得一提、无可挑剔 |
| 官话 | 至关重要、具有重要意义、充分体现、彰显、体现了……的价值、有助于、综上所述、由此可见、总而言之、一言以蔽之 |
| 路标词 | 首先、其次、值得注意的是、总的来说、总体来看、整体来看、总体来说、总体而言、众所周知、不难看出、由此可见、与此同时、此外、然而、因此、事实上 |
| 模糊归因 | 一般认为、研究表明、数据显示、业内普遍认为、专家认为、观察者指出、有研究显示 |
| 越位与解释 | 很多人以为、你可能会觉得、这说明、这意味着、换句话说、说白了 |

> 词表只用来**提醒**，不当判罪。同一句里命中多个词、又没落到具体项，才是 AI 味。
> 反过来，一个词都没命中，但满句是抽象评价，照样不合格。

---

## 九、批次层面：七条备注别一个模子

单条都合规，一批读下来像流水线，也是 AI 味。

- **打散句式**：有的先给观察，有的先给后果，有的先给位置。不要七条都是"缺少 X，导致 Y"。
- **打散长度**：最短的一条可以只有 20 字，最长的一条可以 150 字。真人写东西长度本来就参差。
- **打散开头**：不要七条都以"左边…"开头。
- **打散判断方向**：平局维度多的时候，两边的备注也不要总写成"左边缺点、右边优点"的固定顺序。
- **写完反查一遍**：改完再读一遍，找出"此外""值得注意的是""真正重要的是"这类第二遍冒出来的话。

---

## 十、来源

以下链接是这次调研里**实际打开并读过正文**的地址（合并去重后）。
其中 wikipedia 与部分 raw.githubusercontent 地址给的是规则原文；英文类规则里的频次数字来自
lieflat-less-ai-tone 与 stop-slop-zh 的实测，正文里标了出处。

**中文"AI 味"识别与去除**

- 去 AI 去味全网最全指南 — https://macin.top/posts/88953ae2
- 如何去除中文文章中的 AI 味（国光量子·AI 课堂）— https://ai-classroom.qubitlab.cc/articles/workflows/remove-ai-flavor
- 为什么 AI 写的文章总有一股"AI味"？6 大特征与 5 步去味方法全解析 — https://www.chooseai.io/news/6916
- 你写的文章？都是 ai 味（少数派）— https://sspai.com/post/106564
- 消除"罪证"：给写作去除"AI味"的不完全手册（2026 版）— https://news.marsbit.co/20260525193812010061.html
- 同上（36 氪 RSS 摘要页）— https://www.first-principle.com.cn/p/dfbb4855-c043-464e-8160-e219f578bce2
- 去 AI 味的方法：兩條線，五項交給機器 — https://paulkuo.tw/wiki/sources/article-de-ai-method
- 去AI味（SkillHub 技能页，12 项减法清单）— https://skillhub.cn/skills/user_5d1c8d00/deai-writer
- 文章去AI味精修（SkillHub 技能页，五类 AI 味分类）— https://skillhub.cn/skills/user_24e9cdd5/de-ai-style-polish
- 读了很多书还是写不好？先把"翻译腔"这 6 个症状自查一遍 — https://post.smzdm.com/p/ak8x0n74/
- 图书编辑加工中常见异形词、语法差错简要例析（人民号）— https://www.peopleapp.com/rmharticle/30028053663
- 去AI味手册 · 反 AI 文风指南 — https://raw.githubusercontent.com/zenghongyao/wangluoxiaoshuozhushou/main/guidelines/%E5%8E%BBAI%E5%91%B3%E6%89%8B%E5%86%8C.md

**开源技能与手册（规则库）**

- Stop AI Slop 中文版 SKILL.md — https://raw.githubusercontent.com/leeguooooo/stop-slop-zh/main/SKILL.md
- VincentOld/stop-slop-zh SKILL.md — https://raw.githubusercontent.com/VincentOld/stop-slop-zh/main/SKILL.md
- VincentOld/stop-slop-zh references/phrases.md — https://raw.githubusercontent.com/VincentOld/stop-slop-zh/main/references/phrases.md
- VincentOld/stop-slop-zh references/structures.md — https://raw.githubusercontent.com/VincentOld/stop-slop-zh/main/references/structures.md
- pencil20388-eng/stop-slop-zh SKILL.md — https://raw.githubusercontent.com/pencil20388-eng/stop-slop-zh/main/SKILL.md
- Humanizer-zh SKILL.md — https://raw.githubusercontent.com/op7418/humanizer-zh/main/SKILL.md
- blader/humanizer SKILL.md（humanizer-zh 的上游）— https://raw.githubusercontent.com/blader/humanizer/main/SKILL.md
- 翻译腔诊断：按词性找病根 — https://raw.githubusercontent.com/liuhlab/liulab-skills/main/skills/unslop-zh/references/ouhua-diagnosis.md
- 去 AI 味：从"像模型写的"到"像人写的" — https://raw.githubusercontent.com/jinne342/fanqie-short-story/main/references/03-deslop.md
- lieflat-less-ai-tone SKILL.md（中文实测）— https://raw.githubusercontent.com/larashero3-dotcom/writing-dna-skill/main/skills/lieflat-less-ai-tone/SKILL.md
- qu-ai-wei SKILL.md — https://raw.githubusercontent.com/baibanbao/qu-ai-wei/main/SKILL.md
- de-ai-writing SKILL.md — https://raw.githubusercontent.com/makarkee/de-ai-writing/main/skills/de-ai-writing/SKILL.md
- de-ai-tone README — https://raw.githubusercontent.com/allenloves/de-ai-tone/master/README.md
- anti-ai-writing-style SKILL.md — https://raw.githubusercontent.com/ama-zingco/anti-ai-writing-skill/main/anti-ai-writing-style/SKILL.md
- anti-ai-writing-skill README — https://raw.githubusercontent.com/ama-zingco/anti-ai-writing-skill/main/README.md
- anti-ai-writing-skill CHANGELOG — https://raw.githubusercontent.com/ama-zingco/anti-ai-writing-skill/main/CHANGELOG.md
- Aboudjem/humanizer-skill SKILL.md — https://raw.githubusercontent.com/Aboudjem/humanizer-skill/main/skills/humanizer/SKILL.md
- Aboudjem/humanizer-skill references/patterns.md — https://raw.githubusercontent.com/Aboudjem/humanizer-skill/main/skills/humanizer/references/patterns.md
- Aboudjem/humanizer-skill references/patterns.zh.md（中文附录，作者标为未验证）— https://raw.githubusercontent.com/Aboudjem/humanizer-skill/main/skills/humanizer/references/patterns.zh.md
- speak-human-tw SKILL.md — https://raw.githubusercontent.com/Raymondhou0917/speak-human-tw/master/SKILL.md
- speak-human-tw references/patterns.md — https://raw.githubusercontent.com/Raymondhou0917/speak-human-tw/master/references/patterns.md
- hardikpandya/stop-slop SKILL.md — https://raw.githubusercontent.com/hardikpandya/stop-slop/main/SKILL.md
- hardikpandya/stop-slop references/phrases.md — https://raw.githubusercontent.com/hardikpandya/stop-slop/main/references/phrases.md
- hardikpandya/stop-slop references/structures.md — https://raw.githubusercontent.com/hardikpandya/stop-slop/main/references/structures.md
- stop-ai-slop-jp SKILL.md（日文版）— https://raw.githubusercontent.com/iKora128/stop-ai-slop-jp/main/SKILL.md
- unslop 中文速查 — https://raw.githubusercontent.com/gydvip555/unslop/main/zh-guide/chinese-quick-guide.md
- KKKKhazix/human-writing README — https://raw.githubusercontent.com/KKKKhazix/human-writing/main/README.md

**判据与原理**

- Wikipedia: Signs of AI writing — https://en.wikipedia.org/wiki/Wikipedia:Signs_of_AI_writing
- Russell, Karpinska & Iyyer (2025), People who frequently use ChatGPT for writing tasks… — https://arxiv.org/abs/2501.15654
- jenna-russell/human_detectors README — https://raw.githubusercontent.com/jenna-russell/human_detectors/main/README.md

**标注与评审意见写法**

- How to write a good rationale when rating AI responses — https://labelingjobs.net/guides/how-to-write-a-good-rationale-when-rating-ai-responses
- 标志理由填写示范（阿里云）— https://help.aliyun.com/document_detail/3063190.html
- FastChat judge_prompts.jsonl — https://raw.githubusercontent.com/lm-sys/FastChat/main/fastchat/llm_judge/data/judge_prompts.jsonl
- Annotation Techniques for AI Evaluation — https://annotation.academy/blog/annotation-techniques-for-ai-evaluation
- 模型两两对比（长度偏差、冗长≠质量）— https://www.potatoannotator.com/zh/docs/guides/pairwise-model-comparison
- policy-to-eval-harness Annotation Guide — https://raw.githubusercontent.com/bibiong/policy-to-eval-harness/main/docs/ANNOTATION_GUIDE.md
- Write annotation guidelines reviewers can apply consistently — https://rubrex.ai/blog/llm-evaluation-annotation-guidelines
- How to write annotation guidelines that annotators actually follow — https://www.one6.ai/resources/how-to-write-annotation-guidelines
- Peer Reviews（先大问题后小问题）— https://writing.wisc.edu/?p=646
- 知识审核意见怎么写 — https://ones.cn/blog/knowledge/knowledge-review-comment-writing-677efbbd93ba8fed
- 知识审核意见是什么 — https://wiz.cn/blog/knowledge/knowledge-review-opinion-acd9652500d2d398
- Acorn: Aspect-wise Commonsense Reasoning Explanation Evaluation — https://arxiv.org/html/2405.04818v2
- Google 工程实践·评审意见怎么写 — https://google.github.io/eng-practices/review/reviewer/comments.html
- The Standard of Code Review — https://raw.githubusercontent.com/google/eng-practices/master/review/reviewer/standard.md
- Write Review Comments — https://raw.githubusercontent.com/jeffreytse/grimoire-core/main/skills/engineering/development/skills/write-review-comments/SKILL.md
- Google 工程实践·看什么该夸 — https://raw.githubusercontent.com/google/eng-practices/master/review/reviewer/looking-for.md
- Conventional Comments — https://conventionalcomments.org/
- How to give constructive feedback — https://www.frontiersin.org/for-reviewers/step-by-step/how-to-give-constructive-feedback
- PLOS ONE Guidelines for Reviewers — https://journals.plos.org/plosone/s/reviewer-guidelines
- Search Quality Rater Guidelines §10.0 — https://static.googleusercontent.com/media/guidelines.raterhub.com/en//searchqualityevaluatorguidelines.pdf
- SemEval-2020 Task 4 §3.2 标注规则 — https://aclanthology.org/2020.semeval-1.39.pdf
- RADIANT-Reasoning Annotation Guidelines — https://huggingface.co/datasets/Noggin-Labs/RADIANT-Reasoning/resolve/main/docs/annotation_guidelines.md
- 过程标注三字段 — https://www.datalion.com.cn/knowledge/ai-2026w48-knowledge-01
- AI 数据标注质检实测 — https://www.imai.lol/ai-data-annotation-quality-review-benchmark
- 企业级大模型回答质量评测指南 — https://cloud.baidu.com/article/11347020
- 质检提示词怎么写 — https://www.mfchange.cn/prompts/zhi-jian-prompt.html
- 客户备注怎么写？少写评价，多留事实 — https://blog.zhinikefu.com/detail/6b040cc2f2151c6f9f9b858b/objective-customer-service-notes.html
- 备注栏里别什么都写 — https://www.163.com/dy/article/LB2NBCAA0556PUAD.html
- 如何表达负面意见：只评价事不评价人 — https://www.peopleapp.com/rmharticle/30028377351
- 文档批注如何委婉表达 — https://www.jianli.com/article/gqlyad.html
- AI 训练师如何判断一条数据的好坏 — https://www.woshipm.com/?p=6421825
- 作文评语之我见（忌拔高）— https://qdwgyxx.com/show/1377
- 评语三步法 — http://wap.yinruiwen.net/63810.xhtml
- 作文批语的"艺术" — http://lqsjyw.30edu.com.cn/Article/dc4e3490-4056-4f3a-9f5f-c264ef37c959.shtml
- 如何批改作文和写评语 — https://www.jiedaba.cn/readnews/9349
- 作文评语怎么写：从"套话"到"心话" — https://www.jiedaba.cn/readnews/63340
