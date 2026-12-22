# 摄影、灯光与生图提示词 逆向体感词典

用于把「一眼 AI 假」「想要电影感」「光不对」等直觉，精确翻译成光学、布光、构图、材质与提示词控制维度。

## 1. 常见哥布林语 → 精准维度与术语

| 哥布林语 / 模糊体感 | 背后可能的精准维度与术语 | 区分锚点（一眼认领用） | 落地说法（给人 / 给 AI） |
| --- | --- | --- | --- |
| 一眼 AI 塑料感 / 假 | 过度磨皮去纹理（Over-Smoothed Texture）；微瑕疵缺失（Sterile Perfection）；次表面散射失真（Unnatural Skin Specular） | 塑料感是皮肤、衣料像涂了蜡没有毛孔、褶皱、灰尘和自然不对称 | 给人：皮肤和材质过于光滑均匀，少了真实的毛孔、细小褶皱和生活磨损痕迹。给 AI：指定自然皮肤纹理（visible pores, slight asymmetry）、哑光织物纤维与细微环境灰尘，禁用「ultra-perfect / flawless」词。 |
| 光线平，人物贴在背景上 | 平光无反差（Flat Frontal Lighting）；缺乏轮廓光/分离光（Missing Rim / Hair Light）；明暗光比过低（Low Key-to-Fill Ratio） | 平光是正面均匀打亮没阴影层次；贴背景是主体边缘和背景亮度粘在一起 | 给人：主体正面太亮太匀，边缘又没有轮廓光把它从背景里剥离出来。给 AI：改用 45° 侧逆主光拉开明暗比（如 4:1），补一束微弱暖色或冷色轮廓光（rim light）分离主体边缘。 |
| 光太硬影子丑 / 太散没立体感 | 硬光小光源（Hard Specular Light）；柔光大光源（Soft Diffused Light）；光质过渡（Shadow Edge Feathering） | 光硬是影子边缘像刀切一样锐利（正午阳光/裸闪）；太散是阴影模糊得像阴天毫无立体感 | 给人：光源太小太近导致阴影边缘生硬难看（或者光源铺得太散把面部体积抹平了）。给 AI：明确写清光源大小与距离（如「large diffused window light from camera left」呈现柔和渐变阴影，而非泛泛说「soft lighting」）。 |
| 构图别扭，没重心 | 视觉失衡（Visual Imbalance）；视线引导缺失（No Leading Lines）；头顶切边/贴框尴尬（Awkward Cropping） | 失衡是一边沉一边空；切边尴尬是刚好切在关节或下巴、头顶贴边窒息 | 给人：主体卡得太满且视觉重量偏向一侧，人物眼神方向又没有留出呼吸空间（lead room）。给 AI：按三分法或明确对称锚点放置主体，在视线/运动前方留出更多负空间，避开关节处裁切。 |
| 太远没压迫 / 贴脸变形 | 焦段透视失真（Focal Length Distortion）；广角桶形夸张（Wide-Angle Foreshortening）；长焦空间压缩（Telephoto Compression） | 贴脸变形是 16–24mm 凑太近鼻子变大脸拉宽；没压迫是距离和焦段选反了 | 给人：离太近用了广角镜头导致五官透视畸变；想拍出紧逼压迫感反而该退远拉长焦。给 AI：人像肖像优先 50–85mm 显自然比例，空间宏大/荒诞张力用 24–28mm，压迫与偷窥感用 135–200mm 长焦压缩。 |
| 想要电影感 / 胶片感色调 | 明暗层次与暗部保留（Filmic Roll-Off）；色彩分离（Split Toning / Teal-Orange）；胶片颗粒与光晕（Subtle Grain & Halation） | 胶片感不是套厚重滤镜，而是高光柔和过渡不死白、暗部带冷偏色调、极轻颗粒 | 给人：把「胶片感」拆成高光柔和高宽容度过渡、低饱和克制配色、微弱自然颗粒和高光边缘轻微光晕。给 AI：描述具体色调关系（如「warm tungsten practicals against cool blue shadows, gentle highlight roll-off, fine 35mm grain」）。 |
| 主体淹没在背景里 | 景深控制失当（Deep DoF Clutter）；明暗对比分离不足（Figure-Ground Separation）；背景元素过杂（Busy Background） | 淹没可能是背景和主体一样清楚（景深太深），也可能是亮暗色相撞在一起 | 给人：前景和背景在清晰度、亮度、饱和度三个维度上都没拉开，主体跳不出来。给 AI：使用浅景深（f/1.8–f/2.8）柔化背景，并让主体处于明/暗或冷/暖对比最集中的区域。 |
| 人物表情僵 / 夸张 | 肌肉动作强度失衡（Over-Acted Expression）；眼神失焦（Dead Eyes / Missing Catchlight）；姿态不自然（Stiff Posing） | AI 表情假常因写「极度开心/震撼」，导致满脸肌肉用力；眼神无光像假人 | 给人：情绪词给得太满，模型把面部肌肉拉夸张了，眼睛里也缺少自然的反光点。给 AI：用低强度具体肌肉动作描述表情（如「slight tension at outer corners of mouth, eyebrows resting level」）并要求眼睛有环境眼神光（catchlight）。 |
| 想拍真实日常 / 纪录片感 | 抓拍感与不完整构图（Candid Off-Moment）；现场实用光源（Practical Lighting）；环境叙事痕迹（Lived-In Environment） | 摆拍感是看镜头笑得端正、背景干干净净像样板间；纪实感是正在干活、有杂物和自然暗角 | 给人：不要让人物正对镜头摆姿势，背景留一点真实的生活杂物和室内台灯/窗光这类实用光源。给 AI：用「candid documentary photo, shot mid-gesture, natural practical lighting, lived-in clutter, unposed」替代「masterpiece / studio」。 |
| 机位太平庸，没气场 | 视平线机位平淡（Eye-Level Neutral）；低机位仰拍张力（Low-Angle Dominance）；高机位俯拍疏离（High-Angle Vulnerability） | 平拍像证件照最安全但最平；仰拍赋予力量或压迫；俯拍放大孤独、渺小或局促 | 给人：相机停在平视高度显得太常规，想加强压迫或气场可以压低机位略微仰拍。给 AI：明确指定机位高度与俯仰角（如「low angle from waist height looking slightly up」或「top-down overhead flat lay」）。 |
| 生图老跑偏，细节糊 | 提示词优先级混乱（Prompt Dilution）；矛盾形容词冲突（Conflicting Tokens）；缺少锚点参考（No Composition/Subject Anchor） | 跑偏常因塞了 80 个相互打架的形容词，模型把算力全稀释在装饰词上了 | 给人：提示词里堆了太多相互冲突的风格词，主体动作、机位和光源反而被埋掉了。给 AI：按「主体与动作 → 场景与空间 → 光线与色温 → 镜头与机位 → 材质瑕疵」固定顺序精简重写，每类只留 1–2 个强约束词。 |
| 画面脏，色调打架 | 光源色温混杂（Mixed Color Temperatures）；色彩方案失焦（Unrestrained Palette）；饱和度失控（Muddy Saturation） | 色调脏常是背景黄、左脸青、衣服红各演各的，没有一个主导环境色 | 给人：画面里同时出现太多不同色温的光源和杂色，整体没有主次色关系。给 AI：锁定 1 个主光源色温 + 至多 1 个辅助对比色（如 60% 中性环境 / 30% 冷暗部 / 10% 暖光点）。 |
| 质感出不来，像贴图 | 掠射光缺失（No Raking Light）；高光材质响应失真（Flat BRDF / Specular）；接触阴影缺失（Missing Contact Shadows） | 质感靠斜射光擦过凹凸表面才显出来；物体像贴上去常因底部少了贴地的深色接触阴影 | 给人：物体底部缺少贴地的接触阴影，光线也不是斜擦表面，所以看不出材质凹凸。给 AI：给粗糙材质加低角度斜射掠射光（raking side light）显出凹凸纹理，并强调物体与支撑面的清晰接触阴影。 |

## 2. 易混概念速辨

- **光质（硬光 vs 柔光）vs 光比（反差大小）**：光质看阴影边缘有多锐利（取决于光源相对大小）；光比看亮面和暗面亮度差几倍。
- **景深（Depth of Field）vs 透视（Perspective）**：景深决定前后虚实范围（光圈/焦距/距离）；透视畸变仅由拍摄距离决定（近大远小）。
- **主光（Key）vs 轮廓光（Rim）**：主光塑造立体体积与情绪；轮廓光只从背侧勾出一条细边把主体和暗背景分开。
- **高光柔过渡（Roll-Off）vs 死白过曝（Clipped Highlights）**：好画面高光哪怕很亮依然保留细节层次渐变；死白是像素值直接撞顶变成一片白块。
