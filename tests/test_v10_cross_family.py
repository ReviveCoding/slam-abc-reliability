import pandas as pd
import pytest

from slam_reliability.evaluation.cross_family import compare_cross_family


def records(method, *, loss=1.0, translation=1.0, rotation=1.0,
            harm=.2, severe=0.0, failure=0.0, runtime=1.0):
    return pd.DataFrame([
        {
            "sequence": f"r{i}",
            "method": method,
            "mean_loss": loss * (1 + .01 * i),
            "translation_rmse_m": translation * (1 + .01 * i),
            "rotation_rmse_deg": rotation * (1 + .01 * i),
            "pair_harm": harm,
            "pair_severe": severe,
            "failure_rate": failure,
            "end_to_end_seconds": runtime,
        }
        for i in range(6)
    ])


def test_cross_family_accuracy_dominance():
    sparse = records("dual_balanced", loss=.8, translation=.8, rotation=.8, harm=.1, runtime=2.)
    direct = records("open3d_hybrid_frozen", loss=1., translation=1., rotation=1., harm=.2, runtime=3.)
    result = compare_cross_family(sparse, direct)
    assert result.competitive and result.accuracy_dominance
    assert result.reliability_efficiency_pareto


def test_cross_family_pareto_without_dominance():
    sparse = records("dual_balanced", loss=1.04, translation=1.04, rotation=1.04,
                     harm=.1, severe=0., failure=0., runtime=.5)
    direct = records("open3d_hybrid_frozen", loss=1., translation=1., rotation=1.,
                     harm=.2, severe=0., failure=0., runtime=1.)
    result = compare_cross_family(sparse, direct)
    assert result.competitive and not result.accuracy_dominance
    assert result.reliability_efficiency_pareto
    assert result.details["pareto_advantage_count"] == 2


def test_cross_family_rejects_insufficient_accuracy_or_alignment():
    sparse = records("dual_balanced", loss=1.2, translation=1.2, rotation=1.2,
                     harm=.1, runtime=.5)
    direct = records("open3d_hybrid_frozen", loss=1., translation=1., rotation=1.,
                     harm=.2, runtime=1.)
    result = compare_cross_family(sparse, direct)
    assert not result.competitive
    with pytest.raises(ValueError):
        compare_cross_family(sparse.iloc[:-1], direct)
    with pytest.raises(ValueError):
        compare_cross_family(sparse, direct.assign(mean_loss=float("nan")))
