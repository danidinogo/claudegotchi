import json
import random
import time

from claudegotchi import game as g


def test_new_game_starts_with_clawd_and_a_roll():
    G = g.Game()
    m = G.message()
    assert m["own"] == [0] and m["act"] == 0
    assert m["co"] >= g.ROLL_COST
    assert m["n"] == len(G.pets)


def test_first_feed_does_not_eat_the_past():
    G = g.Game()
    G.feed({"2026-01-01": 500.0})
    assert G.message()["ate"] == 0


def test_bites_feed_pay_and_poop():
    G = g.Game()
    G.feed({"2026-01-01": 0.0})
    G.s["hunger"] = 10
    coins = G.s["coins"]
    G.feed({"2026-01-01": 6.5})            # 6 bites, 0.5 kept as credit
    m = G.message()
    assert m["ate"] == 6
    assert m["hu"] == 10 + 6 * g.BITE_FOOD
    assert m["co"] == coins + 6
    assert m["po"] == 1
    G.feed({"2026-01-01": 7.0})            # the leftover credit completes a bite
    assert G.message()["ate"] == 7


def test_poops_are_capped_and_cleaning_pays():
    G = g.Game()
    G.feed({"d": 0.0})
    G.feed({"d": 100.0})
    assert G.s["poops"] == g.MAX_POOPS
    coins = G.s["coins"]
    G.clean()
    assert G.s["poops"] == g.MAX_POOPS - 1 and G.s["coins"] == coins + g.CLEAN_COINS


def test_petting_is_limited_per_hour():
    G = g.Game()
    G.s["happy"] = 0
    for _ in range(g.PETS_PER_HOUR + 5):
        G.pet()
    assert G.s["happy"] == g.PETS_PER_HOUR * g.PET_HAPPY


def test_hunger_decays_with_time_and_catch_up_is_capped():
    G = g.Game()
    G.s["hunger"] = 100
    G.s["tick"] = time.time() - 10 * g.HUNGER_EVERY_S
    G.tick()
    assert G.s["hunger"] == 90
    # a state saved a month ago only decays for MAX_CATCHUP_S
    state = dict(G.s, hunger=100, happy=100, tick=time.time() - 30 * 86400, sad_tick=time.time() - 30 * 86400)
    g.STATE_FILE.write_text(json.dumps(state))
    G2 = g.Game()
    assert G2.s["hunger"] == max(0, 100 - g.MAX_CATCHUP_S // g.HUNGER_EVERY_S)


def test_roll_costs_coins_and_refunds_duplicates():
    G = g.Game()
    G.s["coins"] = g.ROLL_COST
    random.seed(1)
    res = G.roll()
    assert res and res["t"] == "roll"
    pid = G.pets[res["i"]]["id"]
    assert pid in G.s["owned"]
    assert G.roll() is None                # broke
    G.s["coins"] = g.ROLL_COST
    G.s["owned"] = [p["id"] for p in G.pets]
    res = G.roll()
    assert res["dup"] and G.s["coins"] == g.DUP_REFUND


def test_roll_odds_follow_tiers(monkeypatch):
    G = g.Game()
    monkeypatch.setattr(G, "_save", lambda: None)     # 4000 rolls, no disk writes
    random.seed(7)
    counts: dict[str, int] = {}
    for _ in range(4000):
        G.s["coins"] = g.ROLL_COST
        tier = G.pets[G.roll()["i"]]["tier"]
        counts[tier] = counts.get(tier, 0) + 1
    assert 0.55 < counts["common"] / 4000 < 0.65
    assert counts.get("mythic", 0) < 100


def test_choose_only_owned_pets():
    G = g.Game()
    G.choose("dino")
    assert G.s["active"] == "clawd"
    G.s["owned"].append("dino")
    G.choose("dino")
    assert G.message()["act"] == G.index["dino"]


def test_state_survives_restart():
    G = g.Game()
    G.s["coins"] = 123
    G.clean()      # no poop: nothing changes, nothing saved
    G.pet()        # saves
    assert g.Game().s["coins"] == 123
