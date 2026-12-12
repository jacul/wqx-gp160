import SwiftUI

/// Settings › GMUD: the stats and skills of the character in GMUD's save, to look at and change.
/// GMUD reads its save only when it starts, so this is for when it isn't running.
struct GMUDView: View {
    private typealias Character = Emulator.GMUDCharacter
    let emulator: Emulator
    @State private var character: Emulator.GMUDCharacter?
    /// What is typed for each stat, in the core's order.
    @State private var entries = [String](repeating: "", count: Int(GMUD_STATS))
    /// The skills as the screen has them, each with the level typed for it.
    @State private var skills: [SkillEntry] = []
    private struct SkillEntry: Identifiable {
        let number: Int
        var level: String
        var id: Int { number }
    }
    /// Saved since the screen opened; the note of it shows while nothing has been changed since.
    @State private var saved = false
    /// The stat being typed, or 100 plus the skill's number, so that saving can put the number pad
    /// away; scrolling does too.
    @FocusState private var typing: Int?

    private static let attributes = [(Int(GMUD_STRENGTH), "膂力"), (Int(GMUD_AGILITY), "敏捷"), (Int(GMUD_INSIGHT), "悟性"),
                                     (Int(GMUD_CONSTITUTION), "根骨"), (Int(GMUD_LOOKS), "Looks")]

    var body: some View {
        Group {
            if let character {
                form(character)
            } else {
                ContentUnavailableView {
                    Label("No Saved Character", systemImage: "figure.martial.arts")
                } description: {
                    Text("GMUD saves when a new character is made, and from 功能 → 存档 in its menu.")
                }
            }
        }
        .navigationTitle("英雄坛说")
        .navigationBarTitleDisplayMode(.inline)
        .toolbar {
            if character != nil {
                ToolbarItem(placement: .confirmationAction) {
                    Button("Save", action: save).disabled(!changed)
                }
            }
        }
        .onAppear(perform: load)
    }

    private func form(_ character: Emulator.GMUDCharacter) -> some View {
        Form {
            Section {
                LabeledContent(character.name.isEmpty ? "Character" : character.name,
                               value: character.kind)
            } footer: {
                if saved && !changed { Label("Saved. GMUD reads it the next time it starts.", systemImage: "checkmark.circle.fill").foregroundStyle(.green) }
            }
            Section {
                ForEach(Self.attributes, id: \.0) { stat, label in
                    LabeledContent {
                        field(stat, label)
                    } label: {
                        Text(label)
                        if character.raised[stat] > 0 { Text("+\(character.raised[stat]) from skills") }
                    }
                }
            } header: {
                Text("Attributes")
            } footer: {
                Text("As the character was made. GMUD adds a tenth of the level of 基本拳脚, 基本轻功, 读书识字, 基本内功 and 驻颜术 on top.")
            }
            Section {
                pair("生命", Int(GMUD_HP), Int(GMUD_HP_MAX))
                pair("内力", Int(GMUD_FORCE), Int(GMUD_FORCE_MAX))
                if character.sect == Int(GMUD_MOUNT_MAO) { pair("法力", Int(GMUD_MANA), Int(GMUD_MANA_MAX)) }
                pair("食物", Int(GMUD_FOOD), Int(GMUD_FOOD_MAX))
                pair("饮水", Int(GMUD_WATER), Int(GMUD_WATER_MAX))
            } header: {
                Text("Now / Limit")
            } footer: {
                Text("生命 can be \(character.hpMost) at most: 100, plus 20 for each year of age from 14 up to 25, plus a quarter of the 内力 limit. Raise those for more.")
            }
            Section {
                LabeledContent("经验") { field(Int(GMUD_EXP), "经验") }
                LabeledContent("潜能") { field(Int(GMUD_POTENTIAL), "潜能") }
                LabeledContent("金钱") { field(Int(GMUD_MONEY), "金钱") }
                LabeledContent("Age") { field(Int(GMUD_AGE), "Age") }
                LabeledContent("福缘") {
                    numberField($entries[Int(GMUD_FORTUNE)], digits: 3, most: 255, focus: Int(GMUD_FORTUNE), label: "福缘")
                }
            } footer: {
                Text("Age follows play time, a year for roughly every 16 hours, so changing it changes the play time. 福缘 (0 to 255) is never shown in the game: the tasks 顾炎武 pays for are worth a random amount below it plus one below 悟性.")
            }
            Section {
                ForEach($skills) { $skill in
                    LabeledContent {
                        numberField($skill.level, digits: 3, most: 255, focus: 100 + skill.number, label: Character.skillName(skill.number))
                    } label: {
                        Text(Character.skillName(skill.number))
                        Text(Character.skillKind(skill.number))
                    }
                }
                .onDelete { skills.remove(atOffsets: $0) }
                Menu {
                    ForEach(Character.skillKinds.indices, id: \.self) { kind in
                        Menu(Character.skillKinds[kind]) {
                            ForEach(Character.skillNames.indices.filter { number in
                                Character.skillKindOf[number] == kind && !skills.contains { $0.number == number }
                            }, id: \.self) { number in
                                Button(Character.skillNames[number]) { skills.append(SkillEntry(number: number, level: "1")) }
                            }
                        }
                    }
                } label: {
                    Label("Add a Skill", systemImage: "plus")
                }
                .disabled(skills.count >= Int(GMUD_MAX_SKILLS))
            } header: {
                Text("Skills")
            } footer: {
                Text("Levels run from 1 to 255, and a character has room for \(Int(GMUD_MAX_SKILLS)) skills. Swipe a skill to take it away.")
            }
        }
        .scrollDismissesKeyboard(.immediately)
    }

    /// A stat and its limit, as the game shows them: 100/375.
    private func pair(_ label: String, _ now: Int, _ limit: Int) -> some View {
        LabeledContent(label) {
            HStack(spacing: 6) {
                field(now, label)
                Text("/").foregroundStyle(.secondary)
                field(limit, "\(label) limit").frame(width: 72)
            }
        }
    }

    private func field(_ stat: Int, _ label: String) -> some View {
        numberField($entries[stat], digits: 10, focus: stat, label: label)
    }

    /// A place to type a number of so many digits at most; one over `most` becomes `most` at once.
    private func numberField(_ text: Binding<String>, digits: Int, most: Int? = nil, focus: Int, label: String) -> some View {
        TextField("0", text: text)
            .focused($typing, equals: focus)
            .numberEntry(text, digits: digits, most: most, label: label)
    }

    /// What the entries come to. One left empty keeps what the save has; one too large to read
    /// counts as the most there is, which the core then holds to what fits.
    private var typed: [UInt32]? {
        guard let character else { return nil }
        return entries.indices.map { UInt32(entries[$0]) ?? (entries[$0].isEmpty ? character.stats[$0] : .max) }
    }

    /// The skills with the levels typed. One left empty keeps its level, or starts at 1 if it is
    /// new; one set to 0 goes, as the core leaves out a skill without a level.
    private var typedSkills: [Character.Skill] {
        skills.map { entry in
            let had = character?.skills.first { $0.number == entry.number }?.level
            return Character.Skill(number: entry.number, level: min(Int(entry.level) ?? had ?? 1, 255))
        }
    }

    private var changed: Bool {
        typed != character?.stats || typedSkills != character?.skills
    }

    private func load() {
        character = emulator.gmudCharacter()
        guard let character else { return }
        entries = character.stats.map(String.init)
        skills = character.skills.map { SkillEntry(number: $0.number, level: String($0.level)) }
    }

    private func save() {
        guard let typed, emulator.setGMUD(stats: typed, skills: typedSkills) else { return }
        typing = nil
        load() /* the core held each stat to what the save and the game allow */
        saved = true
    }
}

private extension View {
    /// A text field for a number of so many digits at most; one over `most` becomes `most` at once.
    func numberEntry(_ text: Binding<String>, digits: Int, most: Int?, label: String) -> some View {
        keyboardType(.numberPad)
            .multilineTextAlignment(.trailing)
            .monospacedDigit()
            .accessibilityLabel(label)
            /* Put right once typed, not on the way in: the field only shows a correction when what
               it is bound to changes, and a correction back to what was there before wouldn't. */
            .onChange(of: text.wrappedValue) { _, new in
                var fixed = String(new.filter(\.isASCII).filter(\.isNumber).drop { $0 == "0" })
                if fixed.isEmpty && new.contains("0") { fixed = "0" }
                fixed = String(fixed.prefix(digits))
                if let most, let number = Int(fixed), number > most { fixed = String(most) }
                if fixed != new { text.wrappedValue = fixed }
            }
    }
}

/// Settings › GMUD › Things Carried: what the character carries in the GMUD that runs now. The
/// game doesn't save these and hands out the same few each time it starts, so this is for while
/// it runs, and what is changed lasts until GMUD next starts.
struct GMUDItemsView: View {
    let emulator: Emulator
    /// What the game had when last looked at; nil when GMUD isn't running.
    @State private var had: [Emulator.GMUDItem]?
    /// One row a place, as the game has them: food and medicine with the count typed for them.
    @State private var rows: [Row] = []
    private struct Row: Identifiable {
        let id = UUID()
        let number: Int
        var count: String
        let worn: Bool
    }
    @State private var saved = false
    @FocusState private var typing: UUID?
    /// Items 77 and 78, the character's own weapon and armour, which the game names from the save.
    @State private var own: [Int: Emulator.GMUDOwnItem] = [:]

    private static let tabs = ["食物", "药物", "武器", "装备", "其它"]

    var body: some View {
        Group {
            if had != nil {
                form
            } else {
                ContentUnavailableView {
                    Label("GMUD Isn't Running", systemImage: "bag")
                } description: {
                    Text("GMUD doesn't save what a character carries: every time it starts it hands out the same few things. Start GMUD on the GP160 and come back to change them while it runs.")
                }
            }
        }
        .navigationTitle("Things Carried")
        .navigationBarTitleDisplayMode(.inline)
        .toolbar {
            if had != nil {
                ToolbarItem(placement: .confirmationAction) {
                    Button("Save", action: save).disabled(!changed)
                }
            }
        }
        .onAppear(perform: load)
    }

    private var form: some View {
        Form {
            Section {
                LabeledContent("Places", value: "\(rows.count) of \(Int(GMUD_MAX_ITEMS))")
            } footer: {
                if saved && !changed {
                    Label("Changed in the running game. GMUD's 物品 menu shows it the next time it opens.", systemImage: "checkmark.circle.fill")
                        .foregroundStyle(.green)
                } else {
                    Text("These last until GMUD next starts. Food and medicine stack, up to 255; anything else takes a place each.")
                }
            }
            ForEach(Self.tabs.indices, id: \.self) { tab in
                let inTab = $rows.filter { Self.tab(of: $0.wrappedValue.number) == tab }
                if !inTab.isEmpty {
                    Section(Self.tabs[tab]) {
                        ForEach(inTab) { row in
                            line(row)
                        }
                    }
                }
            }
            Section {
                Menu {
                    ForEach(Self.tabs.indices, id: \.self) { tab in
                        Menu(Self.tabs[tab]) {
                            ForEach(addable(in: tab), id: \.self) { number in
                                Button {
                                    rows.append(Row(number: number, count: "1", worn: false))
                                } label: {
                                    Text(Self.name(number))
                                    let effects = Self.effects(number)
                                    if !effects.isEmpty { Text(effects) }
                                }
                            }
                        }
                    }
                } label: {
                    Label("Add an Item", systemImage: "plus")
                }
                .disabled(rows.count >= Int(GMUD_MAX_ITEMS))
            } footer: {
                Text("Swipe an item to take it away. Something worn or wielded stays: take it off in the game first.")
            }
        }
        .scrollDismissesKeyboard(.immediately)
    }

    private func line(_ row: Binding<Row>) -> some View {
        let item = row.wrappedValue
        return LabeledContent {
            if item.worn {
                Text("Worn").foregroundStyle(.secondary)
            } else if Self.stacks(item.number) {
                TextField("1", text: row.count)
                    .focused($typing, equals: item.id)
                    .numberEntry(row.count, digits: 3, most: 255, label: Self.name(item.number))
            }
        } label: {
            if let own = own[item.number] {
                Text(own.name.isEmpty ? Self.name(item.number) : own.name)
                let effects = Self.effects(own)
                if !effects.isEmpty { Text(effects) }
            } else {
                Text(Self.name(item.number))
                let effects = Self.effects(item.number)
                if !effects.isEmpty { Text(effects) }
            }
        }
        .swipeActions {
            if !item.worn {
                Button("Take Away", role: .destructive) { rows.removeAll { $0.id == item.id } }
            }
        }
    }

    /// Items that can be added under a tab: any but food or medicine already carried, which
    /// stacks instead.
    private func addable(in tab: Int) -> [Int] {
        (1..<Int(GMUD_ITEM_NUMBERS)).filter { number in
            Self.tab(of: number) == tab && !Self.itemNames[number].isEmpty &&
                !(Self.stacks(number) && rows.contains { $0.number == number })
        }
    }

    /// What the rows come to, besides worn things: each number with how many in all, in the order
    /// first met. A count left empty keeps what the game has; 0 takes the item away.
    private func wanted(_ rows: [Row]) -> [Emulator.GMUDItem] {
        var out: [Emulator.GMUDItem] = []
        for row in rows where !row.worn {
            let had = self.had?.first { $0.number == row.number && !$0.worn }?.count ?? 1
            let count = Self.stacks(row.number) ? min(Int(row.count) ?? had, 255) : 1
            if let i = out.firstIndex(where: { $0.number == row.number }) {
                out[i].count += count
            } else {
                out.append(Emulator.GMUDItem(number: row.number, count: count))
            }
        }
        return out
    }

    private var changed: Bool {
        guard let had else { return false }
        return wanted(rows) != wanted(Self.rows(had))
    }

    private static func rows(_ items: [Emulator.GMUDItem]) -> [Row] {
        items.map { Row(number: $0.number, count: String($0.count), worn: $0.worn) }
    }

    private func load() {
        had = emulator.gmudItems()
        rows = had.map(Self.rows) ?? []
        own = [:]
        for number in [Int(GMUD_OWN_WEAPON), Int(GMUD_OWN_ARMOUR)] { own[number] = emulator.gmudOwnItem(number) }
    }

    private func save() {
        guard emulator.setGMUD(items: wanted(rows)) else { return load() } /* GMUD has stopped */
        typing = nil
        load() /* the core kept worn things and held the rest to what fits */
        saved = true
    }

    static func stacks(_ number: Int) -> Bool {
        let kind = Int(gmud_item_kind(UInt32(number)))
        return kind == Int(GMUD_FOOD_ITEM) || kind == Int(GMUD_MEDICINE)
    }

    /// The game's tab for an item: books and other things share 其它.
    static func tab(of number: Int) -> Int {
        min(max(Int(gmud_item_kind(UInt32(number))), 0), tabs.count - 1)
    }

    /// What an item does, in the game's words: 刀 攻击 55 命中 +5 闪避 -3, or 食物 +160 (as
    /// tools/gmud_save.py writes it).
    static func effects(_ number: Int) -> String {
        var info = gmud_item_stats()
        guard gmud_item_info(UInt32(number), &info) == 0 else { return "" }
        let weapons = [1: "刀", 6: "剑", 7: "杖", 9: "鞭"]
        func signed(_ v: Int32) -> String { v > 0 ? "+\(v)" : "\(v)" }
        var parts: [String] = []
        switch Int(info.kind) {
        case Int(GMUD_FOOD_ITEM):
            if info.food != 0 { parts.append("食物 +\(info.food)") }
            if info.water != 0 { parts.append("饮水 +\(info.water)") }
        case Int(GMUD_MEDICINE):
            parts.append(info.force_max != 0 ? "内力上限 +\(info.force_max)" : "生命 +\(info.hp)")
        case Int(GMUD_WEAPON), Int(GMUD_ARMOUR):
            if let kind = weapons[Int(info.weapon)] { parts.append(kind) }
            if info.attack != 0 { parts.append("攻击 \(info.attack)") }
            if info.defense != 0 { parts.append("防御 \(info.defense)") }
            if info.hit != 0 { parts.append("命中 \(signed(info.hit))") }
            if info.dodge != 0 { parts.append("闪避 \(signed(info.dodge))") }
        default: break
        }
        return parts.joined(separator: " ")
    }

    /// What the character's own weapon does when wielded: its kind and level, then what gmud_gold.py's
    /// copy of GMUD adds (刀 3级 攻击 11 命中 +7 根骨 +15). The game as it came adds nothing.
    static func effects(_ own: Emulator.GMUDOwnItem) -> String {
        let weapons = [1: "刀", 6: "剑", 7: "杖", 9: "鞭"]
        let attributes = ["膂力", "敏捷", "悟性", "根骨", "容貌"]
        var parts: [String] = []
        if let kind = weapons[own.weapon] { parts.append(kind) }
        if own.level > 0 { parts.append("\(own.level)级") }
        guard own.bonuses else { return parts.joined(separator: " ") }
        if own.attack != 0 { parts.append("攻击 \(own.attack)") }
        if own.hit != 0 { parts.append("命中 +\(own.hit)") }
        if own.dodge != 0 { parts.append("闪避 +\(own.dodge)") }
        if own.poison != 0 { parts.append("毒 \(own.poison)") }
        if let a = own.attribute, own.raise != 0, attributes.indices.contains(a) { parts.append("\(attributes[a]) +\(own.raise)") }
        return parts.joined(separator: " ")
    }

    static func name(_ number: Int) -> String {
        itemNames.indices.contains(number) && !itemNames[number].isEmpty ? itemNames[number] : "Item \(number)"
    }

    /// The game's items by number (first bank, from $8C3F); 77 and 78 it names from the save.
    static let itemNames = [
        "", "烤鸡腿", "包子", "酥油茶", "翡翠豆腐", "猪肉", "糖葫芦", "白玉豆腐", "金创药", "生肌膏", "海外仙丹",
        "钢刀", "菜刀", "匕首", "檀香扇", "护手钩", "杀猪刀", "长剑", "缝衣针", "麻绳", "园工剪", "钢杖", "长鞭",
        "鬼头刀", "紫金刀", "梨花鞭", "拂尘", "柳玉刀", "红拂", "白玉萧", "花蝶扇", "河豚毒", "精钢杖", "青锋剑",
        "铁拐", "铁剑", "楚妃剑", "凝碧剑", "细剑", "黑衣", "老花镜", "绿牡丹", "布衣", "精制布衣", "皮背心",
        "粉红绸衫", "红杜鹃", "绣花小鞋", "白玫瑰", "茶花", "轻花绸衫", "洒花缎鞋", "宝蓝缎衫", "夜行衣", "渌水罗衣",
        "轻纱长裙", "黑眼罩", "披风", "武道服", "道袍", "白罗袍", "绸袍", "金锁子甲", "降魔袍", "霓虹羽衣", "雪山白袍",
        "亮银甲", "豹皮", "拳经", "焦黄纸页", "惊天刀谱", "手抄本", "毛笔", "钓杆", "鲤鱼", "牛皮束带", "鱼篓", "", "",
        "青龙坛地图", "地罡坛地图", "朱雀坛地图", "山岚坛地图", "玄武坛地图", "紫煞坛地图", "天徽坛地图", "白虎坛地图",
        "石料", "王蛇胆", "王蛇皮", "兽王令牌", "茅山令牌",
    ]
}

extension Emulator.GMUDCharacter {
    private static let sects = ["普通百姓", "八卦门", "花间派", "红莲教", "尹贺谷", "太极门", "雪山剑派", "兽王派", "茅山派"]

    /// 男 · 普通百姓
    var kind: String {
        "\(female ? "女" : "男") · \(Self.sects.indices.contains(sect) ? Self.sects[sect] : "门派 \(sect)")"
    }

    /// The game's skills by number, and the kind of each as a place in `skillKinds`.
    static let skillNames = [
        "基本内功", "基本拳脚", "基本剑术", "基本刀法", "基本法术", "基本杖法", "基本鞭法", "基本轻功", "基本招架",
        "读书识字", "驻颜术", "八卦刀", "八卦游身掌", "八阵八卦掌", "混元一气功", "游龙身法", "飞蝶身法", "花团鞭法",
        "柳叶刀法", "一剪梅花手", "三花聚顶", "鹤翔身法", "红莲教义", "乱披风杖法", "太祖长拳", "普天同济", "扶桑忍术",
        "无法拳", "无影遁形", "川枫一刀流", "太极剑", "太极拳", "太极神功", "万流归一", "玄虚刀法", "踏雪无痕",
        "雪山内功", "入门十三式", "雪山剑法", "雪影擒拿手", "五禽戏", "鳄灵刀", "赤尻连拳", "猛虎拳", "鹰爪功",
        "龙象般若功", "灵符身法", "天师掌法", "谷衣心法", "天师正道", "万鸦咒", "玄冰咒", "五雷咒", "灵通心诀",
    ]
    static let skillKindOf = "301161124551003221103251033021103212311021000320356665".compactMap(\.wholeNumberValue)
    static let skillKinds = ["拳脚", "兵刃", "轻功", "内功", "招架", "知识", "法术"]

    static func skillName(_ number: Int) -> String {
        skillNames.indices.contains(number) ? skillNames[number] : "Skill \(number)"
    }

    static func skillKind(_ number: Int) -> String {
        skillKindOf.indices.contains(number) ? skillKinds[skillKindOf[number]] : ""
    }
}

/// Settings › GMUD › Backups: copies of GMUD's save, to keep and to put back. Like the character's
/// screen, this is for when GMUD isn't running.
struct GMUDBackupsView: View {
    let emulator: Emulator
    @State private var backups: [Emulator.GMUDBackup] = []
    @State private var saved: Emulator.GMUDCharacter?
    /// The backup asked for, until the question whether to put it back is answered.
    @State private var asked: Emulator.GMUDBackup?
    @State private var done: String?
    @State private var problem: String?

    var body: some View {
        List {
            Section {
                Button(action: backUp) { Label("Back Up Now", systemImage: "square.and.arrow.down") }
                    .disabled(saved == nil)
            } footer: {
                if let done {
                    Label(done, systemImage: "checkmark.circle.fill").foregroundStyle(.green)
                } else if let saved {
                    Text("Keeps a copy of GMUD's save as it is now (\(saved.name), \(saved.kind)) in Files › GP160 › GMUD saves.")
                } else {
                    Text("GMUD has no saved character to back up.")
                }
            }
            Section {
                if backups.isEmpty { Text("None yet").foregroundStyle(.secondary) }
                ForEach(backups) { backup in
                    Button { asked = backup } label: { row(backup) }
                        .deleteDisabled(!backup.ours)
                        /* Asked on the row itself, so the question appears at the backup tapped. */
                        .confirmationDialog("Restore \(backup.character.name)?",
                                            isPresented: Binding(get: { asked?.id == backup.id }, set: { if !$0 { asked = nil } }),
                                            titleVisibility: .visible) {
                            Button("Restore", role: .destructive) { restore(backup) }
                        } message: {
                            Text(saved == nil ? "It becomes GMUD's save." : "It replaces the character GMUD has saved now.")
                        }
                }
                .onDelete { offsets in
                    offsets.forEach { emulator.delete(backups[$0]) }
                    load()
                }
            } header: {
                Text("Backups")
            } footer: {
                Text("Tap one to put it back as GMUD's save. Saves inside the folders Back Up All Files made are listed too.")
            }
        }
        .navigationTitle("Backups")
        .navigationBarTitleDisplayMode(.inline)
        .onAppear(perform: load)
        .alert("Can't Restore", isPresented: Binding(get: { problem != nil }, set: { if !$0 { problem = nil } })) {
            Button("OK") {}
        } message: {
            Text(problem ?? "")
        }
    }

    private func row(_ backup: Emulator.GMUDBackup) -> some View {
        let c = backup.character
        /* Colours by name: inside a button, the styles would come out as shades of its tint. */
        return VStack(alignment: .leading, spacing: 2) {
            HStack {
                Text(c.name.isEmpty ? "Character" : c.name).foregroundStyle(Color.primary)
                Spacer()
                Text(backup.date.formatted(date: .abbreviated, time: .shortened))
            }
            Text("\(c.kind) · 经验 \(c.stats[Int(GMUD_EXP)]) · 金钱 \(c.stats[Int(GMUD_MONEY)])").font(.caption)
            if !backup.ours { Text(backup.folder).font(.caption2) }
        }
        .foregroundStyle(Color.secondary)
    }

    private func load() {
        saved = emulator.gmudCharacter()
        backups = emulator.gmudBackups()
    }

    private func backUp() {
        done = emulator.backUpGMUD() ? "Backed up." : nil
        load()
    }

    private func restore(_ backup: Emulator.GMUDBackup) {
        switch emulator.restoreGMUD(backup) {
        case .restored: done = "Restored \(backup.character.name). GMUD reads it the next time it starts."
        case .failed(let message): problem = message
        }
        load()
    }
}

/// Settings › GMUD › Play Time & Tasks: the running game's clock, the tasks 顾炎武 pays for with
/// what each is worth, and 捕快's bounty, with the clock to move on rather than wait. Like the
/// things carried, this is for while GMUD runs.
struct GMUDTimeView: View {
    let emulator: Emulator
    /// The play time when last looked at; nil when GMUD isn't running.
    @State private var ticks: Int?
    @State private var tasks: Emulator.GMUDTasks?
    @State private var bounty: Emulator.GMUDBounty?
    private static let givers = ["村长", "中年妇人", "平一指"] /* in the core's order, GMUD_TASK_VISIT on */
    /// How much time the Pass button passes, in minutes.
    @State private var minutes = 1
    private static let most = 60

    var body: some View {
        Group {
            if let ticks {
                form(ticks)
            } else {
                ContentUnavailableView {
                    Label("GMUD Isn't Running", systemImage: "hourglass")
                } description: {
                    Text("Tasks and their timers live only in the running game. Start GMUD on the GP160 and come back to move its clock on.")
                }
            }
        }
        .navigationTitle("Play Time & Tasks")
        .navigationBarTitleDisplayMode(.inline)
        .task {
            /* The game plays on behind this screen. */
            while !Task.isCancelled {
                load()
                try? await Task.sleep(for: .seconds(1))
            }
        }
    }

    private func form(_ ticks: Int) -> some View {
        Form {
            Section {
                LabeledContent("Played", value: Self.duration(ticks))
            }
            Section {
                /* The stepper for a minute at a time, the slider to get far quickly. */
                Stepper(value: $minutes, in: 1...Self.most) {
                    LabeledContent("Time to Pass", value: Self.duration(minutes * Int(GMUD_TICKS_PER_MINUTE)))
                }
                Slider(value: Binding(get: { Double(minutes) }, set: { minutes = Int($0.rounded()) }),
                       in: 1...Double(Self.most), step: 1) {
                    Text("Time to Pass")
                } minimumValueLabel: {
                    Text("1 min")
                } maximumValueLabel: {
                    Text(Self.duration(Self.most * Int(GMUD_TICKS_PER_MINUTE)))
                }
                Button("Pass \(Self.duration(minutes * Int(GMUD_TICKS_PER_MINUTE)))") {
                    pass(minutes * Int(GMUD_TICKS_PER_MINUTE))
                }
            } footer: {
                Text("GMUD counts about \(Int(GMUD_TICKS_PER_MINUTE)) ticks a minute of play. Passing time moves that count on, as if you had played on: the tasks' timers follow it, and so does the age, a year for every 16 hours. A save made afterwards keeps it.")
            }
            if let tasks {
                Section {
                    ForEach(Self.givers.indices, id: \.self) { kind in
                        taskRow(kind, tasks.tasks[kind], ticks)
                    }
                    LabeledContent("A Claim Now Pays",
                                   value: tasks.claimable ? "\(tasks.claim) 经验, or \(tasks.claim / 2) 潜能" : "Nothing yet")
                } header: {
                    Text("顾炎武's Tasks")
                } footer: {
                    Text("A task's worth is rolled when it is given: a random amount below 福缘 (now \(tasks.fortune)) and another below 悟性 (now \(tasks.insight)), or from 200 on, 200 and the 福缘 part again. Once a finished task has been reported to its giver, 顾炎武 pays three times the worth of every task that counts, 70% of the time as 经验, otherwise half of it as 潜能.")
                }
            }
            Section {
                if let bounty, bounty.state != .none {
                    LabeledContent("Villain", value: bounty.name)
                    LabeledContent("Level", value: "\(bounty.level)")
                    LabeledContent("Reward", value: "\(bounty.reward) 经验, \(bounty.reward / 4) 潜能")
                    LabeledContent("Now", value: status(bounty, ticks))
                    if let wait = wait(bounty, ticks) {
                        Button(bounty.state == .running ? "Pass Until It Runs Out" : "Pass Until the Next One") { pass(wait) }
                    }
                } else {
                    Text("None given").foregroundStyle(.secondary)
                }
            } header: {
                Text("捕快's Bounty")
            } footer: {
                Text("A bounty runs out \(Self.duration(Int(GMUD_BOUNTY_TICKS))) after it is given; asking 捕快 then gives a new one a level lower, not under 1. After a kill, he gives the next, a level higher, once \(Self.duration(Int(GMUD_BOUNTY_REST))) have passed since the last was given.")
            }
        }
    }

    /// A task: its giver, what it asks for and whether it counts, and its worth.
    private func taskRow(_ kind: Int, _ task: Emulator.GMUDTasks.Task, _ ticks: Int) -> some View {
        LabeledContent {
            if task.state != .none || task.counts && task.worth > 0 { Text("\(task.worth)") }
        } label: {
            Text(Self.givers[kind])
            Text(describe(kind, task, ticks))
        }
    }

    private func describe(_ kind: Int, _ task: Emulator.GMUDTasks.Task, _ ticks: Int) -> String {
        switch task.state {
        case .none:
            /* A claim leaves a paid task's worth behind, which counts while its stamp does. */
            return task.counts && task.worth > 0 ? "None; the last one, paid, \(counting(task, ticks))" : "None"
        case .given:
            let what = switch kind {
            case Int(GMUD_TASK_VISIT): "Visit \(npc(task.target))"
            case Int(GMUD_TASK_BRING): "Bring \(GMUDItemsView.name(task.target))"
            default: "Defeat \(npc(task.target))"
            }
            return "\(what); \(counting(task, ticks))"
        case .done: return "Done, to be told to \(Self.givers[kind]); \(counting(task, ticks))"
        case .reported: return "Reported; \(counting(task, ticks))"
        }
    }

    /// Whether, and for how long, a task counts at 顾炎武.
    private func counting(_ task: Emulator.GMUDTasks.Task, _ ticks: Int) -> String {
        guard task.counts else { return task.state == .reported ? "too late to count" : "counts once reported" }
        let left = task.countsUntil - ticks
        return left > 1_000_000 ? "counts at every claim" : "counts for \(Self.duration(left))"
    }

    private func npc(_ number: Int) -> String {
        emulator.gmudNPCName(number) ?? "NPC \(number)"
    }

    private func status(_ bounty: Emulator.GMUDBounty, _ ticks: Int) -> String {
        switch bounty.state {
        case .running: "Runs out in \(Self.duration(bounty.given + Int(GMUD_BOUNTY_TICKS) - ticks))"
        case .ranOut: "Ran out: ask 捕快 for a new one"
        case .killed:
            ticks > bounty.given + Int(GMUD_BOUNTY_REST)
                ? "Killed: 捕快 has the next one"
                : "Killed: the next one in \(Self.duration(bounty.given + Int(GMUD_BOUNTY_REST) + 1 - ticks))"
        case .none: ""
        }
    }

    /// The ticks left until a running bounty runs out, or until 捕快 gives the next after a kill;
    /// nil when there is nothing to wait for.
    private func wait(_ bounty: Emulator.GMUDBounty, _ ticks: Int) -> Int? {
        let until = switch bounty.state {
        case .running: bounty.given + Int(GMUD_BOUNTY_TICKS)
        case .killed: bounty.given + Int(GMUD_BOUNTY_REST) + 1
        default: ticks
        }
        return until > ticks ? until - ticks : nil
    }

    private func pass(_ ticks: Int) {
        _ = emulator.passGMUDTime(ticks: ticks)
        load()
    }

    /// Ticks as minutes of play, to the nearest but at least 1 for any: "27 min", "2 h 5 min".
    private static func duration(_ ticks: Int) -> String {
        let minutes = ticks <= 0 ? 0 : max((ticks + Int(GMUD_TICKS_PER_MINUTE) / 2) / Int(GMUD_TICKS_PER_MINUTE), 1)
        return minutes < 60 ? "\(minutes) min" : minutes % 60 == 0 ? "\(minutes / 60) h" : "\(minutes / 60) h \(minutes % 60) min"
    }

    private func load() {
        ticks = emulator.gmudPlayTime()
        tasks = emulator.gmudTasks()
        bounty = emulator.gmudBounty()
    }
}
