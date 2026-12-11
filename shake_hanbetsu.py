#!/usr/bin/env python3
"""L ShakeBT（SHAKE BONUS TRIGGER / 大都技研）設定判別 — ベイズ推定

使い方（ダイトモ「現在の中断データ」の値を入れる）:
  python3 shake_hanbetsu.py --g 673 --big 3 --reg 0 --cherry 15 --suika 12 --bell 52 \
      --jac-cont-pct 72.7 --jac-end-pct 27.3 --sjac-pct 0

  --g            通常時プレイ数（アプリの確率表示の分母と同じ）
  --bell         アプリの「ベル回数」。ベル合算（A+B, 1/10.3〜1/9.6）として扱う（アプリ表示は普段1/10付近 → 合算と確認）
  --suika        アプリの「スイカ回数」。スイカ合算（A+B）として扱う
  --jac-*-pct    BONUS TRIGGER CHANCE詳細の割合。回数は「終了JAC回数 = BT回数」から逆算
  --bt           終了したBT回数（省略時は BIG回数。BT中に撮ったときは BIG-1 を指定）
  --jac-cont / --jac-end / --sjac   JAC回数が分かっているなら直接指定（%より優先）
  --suika-nadia  ボーナス詳細「赤BIG+スイカ回数」（赤BIG＝ナディアBIG → スイカ+ナディアBIG）
  --bell-reg     ボーナス詳細「REG+ベル回数」（ベル+REG）。項目が無ければ0
  --minutes      残りプレイ時間（分）。4.5秒/Gで残りG数に換算して期待差枚を出す
  --no-full      機械割を通常値で計算（既定は完全攻略値）
  --trophy       コパンダトロフィー 例: --trophy 銅 イナズマ
  --screen       BIG終了画面 例: --screen 青 青 黄   （金・黒は設定示唆なしなので入れない）
  --voice        REGチャレンジベル時のボイス 例: --voice OK Excellent

数値の出典: kenslo65536 / 1geki / nana-press / pachiseven / chonborista（各サイト一致を確認済み）
終了画面・ボイスの出現率は kenslo の「予測値」なので、尤度を弱め（--hint-weight, 既定0.5乗）で使う。
"""
import argparse
import math

SETTINGS = [1, 2, 5, 6]
PAYOUT = {1: 98.6, 2: 100.6, 5: 103.0, 6: 106.1}
PAYOUT_FULL = {1: 100.4, 2: 102.4, 5: 104.9, 6: 108.1}  # 完全攻略時
SEC_PER_G = 4.5
PREFERENCE = [5, 6, 1, 2]   # 打ちたい順（本人の希望）
WARN_S2 = 0.30              # 設定2がこれ以上なら警告

# 通常時の確率分母
BIG = {1: 350.460, 2: 327.680, 5: 341.333, 6: 297.891}
REG = {1: 425.558, 2: 332.670, 5: 409.600, 6: 297.891}
CHERRY = {1: 36.90090, 2: 36.40889, 5: 35.89047, 6: 33.60821}
SUIKA = {1: 65.47053, 2: 63.62718, 5: 60.01465, 6: 58.40998}       # スイカ合算(A+B)
BELL_ALL = {1: 10.29954, 2: 10.20016, 5: 9.89970, 6: 9.59953}      # ベル合算(A+B)
BELL_B = {1: 51.5, 2: 49.7, 5: 48.0, 6: 46.6}
# ベルA = 合算 − ベルB（→ 12.87 / 12.83 / 12.47 / 12.09、公表値 12.8/12.8/12.5/12.1 と一致）
BELL_A = {s: 1 / (1 / BELL_ALL[s] - 1 / BELL_B[s]) for s in SETTINGS}

# 重複当選（BIG/REGの内数）
SUIKA_NADIA = {1: 16384.0, 2: 16384.0, 5: 8192.0, 6: 5461.3}   # スイカ+ナディアBIG（赤BIG）
BELL_REG = {1: 8192.0, 2: 6553.6, 5: 8192.0, 6: 5041.2}        # ベル+REG

# BT中 JAC 振り分け (SJAC, 継続JAC, 終了JAC)
JAC = {1: (0.025, 0.475, 0.500), 2: (0.025, 0.405, 0.570),
       5: (0.025, 0.525, 0.450), 6: (0.025, 0.375, 0.600)}

# コパンダトロフィー: 出たら否定される設定
TROPHY_MIN = {"銅": 2, "イナズマ": 5, "虹": 6}

# BIG終了画面（kenslo予測値, %）
SCREEN = {
    "青": {1: 60.55, 2: 57.42, 5: 54.30, 6: 50.00},
    "黄": {1: 35.94, 2: 37.11, 5: 37.89, 6: 38.67},
    "緑": {1: 3.13, 2: 4.69, 5: 6.25, 6: 7.81},
    "紫": {1: 0.39, 2: 0.78, 5: 1.56, 6: 3.13},
    "虹": {1: 0.0, 2: 0.0, 5: 0.0, 6: 0.39},
}
# REGチャレンジベル入賞時ボイス（kenslo予測値, %）
VOICE = {
    "OK": {1: 79.69, 2: 75.78, 5: 71.48, 6: 68.36},
    "Feel": {1: 15.63, 2: 16.80, 5: 17.58, 6: 18.36},
    "Excellent": {1: 3.13, 2: 4.30, 5: 5.47, 6: 6.64},
    "Unbelievable": {1: 1.56, 2: 3.13, 5: 4.69, 6: 6.25},
    "Amazing": {1: 0.0, 2: 0.0, 5: 0.78, 6: 0.39},
}
NEG_INF = float("-inf")


def binom_ll(k, n, denom):
    p = 1 / denom
    return k * math.log(p) + (n - k) * math.log(1 - p)


def safe_log(x):
    return math.log(x) if x > 0 else NEG_INF


def resolve_jac(a):
    """JAC回数 (sjac, cont, end) を返す。無ければ None。"""
    if a.jac_end is not None:
        return (a.sjac or 0, a.jac_cont or 0, a.jac_end)
    if a.jac_end_pct is None or a.jac_cont_pct is None:
        return None
    end = a.bt if a.bt is not None else a.big
    if not end or a.jac_end_pct <= 0:
        return None
    total = round(end / (a.jac_end_pct / 100))
    cont = round(total * a.jac_cont_pct / 100)
    sjac = round(total * (a.sjac_pct or 0) / 100)
    if sjac + cont + end != total:
        raise SystemExit(f"JAC回数の逆算が合わない（合計{total}, SJAC{sjac}+継続{cont}+終了{end}）。"
                         "--bt か --jac-cont/--jac-end/--sjac で直接指定して")
    # 逆算した回数で%が再現できるか確認
    for name, cnt, pct in (("継続", cont, a.jac_cont_pct), ("終了", end, a.jac_end_pct)):
        if abs(cnt / total * 100 - pct) > 0.06:
            raise SystemExit(f"{name}JAC {cnt}/{total}={cnt / total * 100:.1f}% がアプリ表示{pct}%と不一致。"
                             "BT中に撮った場合は --bt に終了したBT数を指定して")
    return (sjac, cont, end)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--g", type=int, required=True)
    for k in ("suika_nadia", "bell_reg", "big", "reg", "cherry", "suika", "bell", "bt", "jac_cont", "jac_end", "sjac"):
        ap.add_argument("--" + k.replace("_", "-"), dest=k, type=int)
    for k in ("jac_cont_pct", "jac_end_pct", "sjac_pct"):
        ap.add_argument("--" + k.replace("_", "-"), dest=k, type=float)
    ap.add_argument("--trophy", nargs="*", default=[], choices=list(TROPHY_MIN))
    ap.add_argument("--screen", nargs="*", default=[], choices=list(SCREEN))
    ap.add_argument("--voice", nargs="*", default=[], choices=list(VOICE))
    ap.add_argument("--minutes", type=float)
    ap.add_argument("--no-full", action="store_true")
    ap.add_argument("--hint-weight", type=float, default=0.5)
    ap.add_argument("--prior", type=float, nargs=4, default=[1, 1, 1, 1], metavar=("S1", "S2", "S5", "S6"))
    a = ap.parse_args()

    logs = {s: math.log(a.prior[i]) for i, s in enumerate(SETTINGS)}
    lines = [f"通常時 {a.g}G"]

    # ボーナス: 1ゲームの多項分布 {スイカ+ナディアBIG, 他BIG, ベル+REG, 他REG, なし}
    if a.big is not None or a.reg is not None:
        big, reg = a.big or 0, a.reg or 0
        sn, br = a.suika_nadia or 0, a.bell_reg or 0
        if sn > big or br > reg:
            raise SystemExit("重複回数がBIG/REG回数を超えている")
        if a.big is not None:
            lines.append(f"  BIG        {big:>4}回 {f'1/{a.g / big:.1f}' if big else '-':>8}   (設定1 1/{BIG[1]:.1f} 〜 設定6 1/{BIG[6]:.1f})")
        if a.reg is not None:
            lines.append(f"  REG        {reg:>4}回 {f'1/{a.g / reg:.1f}' if reg else '-':>8}   (設定1 1/{REG[1]:.1f} 〜 設定6 1/{REG[6]:.1f})")
        if a.suika_nadia is not None:
            lines.append(f"  ｽｲｶ+ﾅﾃﾞｨｱBIG {sn:>2}回            (設定1 1/16384 / 2 1/16384 / 5 1/8192 / 6 1/5461)")
        if a.bell_reg is not None:
            lines.append(f"  ベル+REG   {br:>4}回            (設定1 1/8192 / 2 1/6554 / 5 1/8192 / 6 1/5041)")
        for s in SETTINGS:
            ps = [1 / SUIKA_NADIA[s], 1 / BELL_REG[s]]
            ps += [1 / BIG[s] - ps[0], 1 / REG[s] - ps[1]]
            ks = [sn, br, big - sn, reg - br]
            if a.big is None:   # BIGが未入力ならBIG側は使わない
                ps, ks = [ps[1], ps[3]], [ks[1], ks[3]]
            elif a.reg is None:
                ps, ks = [ps[0], ps[2]], [ks[0], ks[2]]
            logs[s] += sum(k * math.log(p) for k, p in zip(ks, ps) if k) + (a.g - sum(ks)) * math.log(1 - sum(ps))

    for key, label, table in (("cherry", "チェリー", CHERRY),
                              ("suika", "スイカ(合算)", SUIKA), ("bell", "ベル(合算)", BELL_ALL)):
        k = getattr(a, key)
        if k is None:
            continue
        rate = f"1/{a.g / k:.1f}" if k else "-"
        lines.append(f"  {label:<10} {k:>4}回 {rate:>8}   (設定1 1/{table[1]:.1f} 〜 設定6 1/{table[6]:.1f})")
        for s in SETTINGS:
            logs[s] += binom_ll(k, a.g, table[s])

    jac = resolve_jac(a)
    if jac:
        sj, co, en = jac
        tot = sj + co + en
        lines.append(f"  BT中JAC    SJAC{sj} 継続{co} 終了{en}（継続割合 {co / tot * 100:.1f}%  設定1 47.5 / 2 40.5 / 5 52.5 / 6 37.5）")
        for s in SETTINGS:
            ps, pc, pe = JAC[s]
            logs[s] += sj * math.log(ps) + co * math.log(pc) + en * math.log(pe)

    for t in a.trophy:
        lines.append(f"  トロフィー {t}（設定{TROPHY_MIN[t]}以上濃厚）")
        for s in SETTINGS:
            if s < TROPHY_MIN[t]:
                logs[s] = NEG_INF
    for name, obs, table in (("終了画面", a.screen, SCREEN), ("ボイス", a.voice, VOICE)):
        if obs:
            lines.append(f"  {name}     {' '.join(obs)}（予測値・{a.hint_weight}乗で反映）")
        for o in obs:
            for s in SETTINGS:
                logs[s] += a.hint_weight * safe_log(table[o][s] / 100)

    print("\n".join(lines))
    m = max(logs.values())
    if m == NEG_INF:
        raise SystemExit("全設定が否定された。入力を確認して")
    w = {s: math.exp(v - m) if v > NEG_INF else 0.0 for s, v in logs.items()}
    tot = sum(w.values())
    print("\n設定  事後確率   （打ちたい順 5→6→1→2）")
    for s in PREFERENCE:
        p = w[s] / tot
        print(f"  {s}   {p * 100:5.1f}%  {'█' * round(p * 40)}")
    p2 = w[2] / tot
    if p2 >= WARN_S2:
        print(f"\n⚠ 設定2警戒：{p2 * 100:.1f}%（初当たり軽いがBT継続43%）")
    table = PAYOUT if a.no_full else PAYOUT_FULL
    exp_payout = sum(w[s] / tot * table[s] for s in SETTINGS)
    high = (w[5] + w[6]) / tot
    per_g = 3 * (exp_payout / 100 - 1)
    kind = "通常" if a.no_full else "完全攻略"
    print(f"\n設定5以上 {high * 100:.1f}%   期待機械割({kind}) {exp_payout:.2f}%   期待差枚 {per_g:+.3f}枚/G")
    if a.minutes is not None:
        g = int(a.minutes * 60 / SEC_PER_G)
        print(f"残り{a.minutes:.0f}分 ≒ 最大{g}G → 期待差枚 {per_g * g:+.0f}枚")

if __name__ == "__main__":
    main()
