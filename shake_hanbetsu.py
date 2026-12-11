#!/usr/bin/env python3
"""L ShakeBT 設定判別（ベイズ推定・二項分布）

使い方:
  python3 shake_hanbetsu.py --g 673 --big 3 --reg 0 --cherry 15 --suika 12 [--bell 52]

--g は「通常時プレイ数」（アプリの確率表示の分母と同じ）。
ベルはアプリの集計範囲が解析値と違う可能性が高いため、--use-bell を付けたときだけ判別に使う。
確率は kenslo65536 掲載の近似値。
"""
import argparse
import math

SETTINGS = [1, 2, 5, 6]
TABLE = {
    "big":    {1: 350.460, 2: 327.680, 5: 341.333, 6: 297.891},
    "reg":    {1: 425.558, 2: 332.670, 5: 409.600, 6: 297.891},
    "cherry": {1: 36.90090, 2: 36.40889, 5: 35.89047, 6: 33.60821},
    "suika":  {1: 65.47053, 2: 63.62718, 5: 60.01465, 6: 58.40998},
    "bell":   {1: 10.29954, 2: 10.20016, 5: 9.89970, 6: 9.59953},
}
LABEL = {"big": "BIG", "reg": "REG", "cherry": "チェリー", "suika": "スイカ", "bell": "ベル"}


def loglik(k, n, denom):
    p = 1 / denom
    return k * math.log(p) + (n - k) * math.log(1 - p)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--g", type=int, required=True)
    for key in TABLE:
        ap.add_argument(f"--{key}", type=int)
    ap.add_argument("--use-bell", action="store_true")
    ap.add_argument("--prior", type=float, nargs=4, default=[1, 1, 1, 1],
                    metavar=("S1", "S2", "S5", "S6"))
    a = ap.parse_args()

    used = [k for k in TABLE if getattr(a, k) is not None and (k != "bell" or a.use_bell)]
    print(f"通常時 {a.g}G")
    for k in TABLE:
        v = getattr(a, k)
        if v is None:
            continue
        rate = f"1/{a.g / v:.1f}" if v else "-"
        mark = "" if k in used else "（判別に不使用）"
        print(f"  {LABEL[k]}: {v}回 {rate}{mark}")

    logs = {}
    for i, s in enumerate(SETTINGS):
        logs[s] = math.log(a.prior[i]) + sum(loglik(getattr(a, k), a.g, TABLE[k][s]) for k in used)
    m = max(logs.values())
    tot = sum(math.exp(v - m) for v in logs.values())
    print("\n設定  事後確率")
    for s in SETTINGS:
        p = math.exp(logs[s] - m) / tot
        print(f"  {s}   {p * 100:5.1f}%  {'█' * round(p * 40)}")


if __name__ == "__main__":
    main()
