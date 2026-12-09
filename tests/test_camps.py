

def test_a_forever_mobs_path_is_not_a_camp():
    # 2026-12-08 in game: Primordial Anomaly's 52 spots strung 0.7% apart made "Elite camp, level 25" over the Charred Vale
    from wowgold import camps as CM
    path = [(27 + i * 0.4, 64 + i * 0.5) for i in range(30)]
    assert CM._patrol(path)
    camp = [(30 + (i % 4) * 1.5, 60 + (i // 4) * 1.5) for i in range(12)]     # (12 spawns: a camp)
    assert not CM._patrol(camp)
    sparse = [(20 + i * 2.0, 40) for i in range(25)]                         # (spread out: not one mob's path)
    assert not CM._patrol(sparse)
