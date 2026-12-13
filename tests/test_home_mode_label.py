from mylinux.design import data
from mylinux.home.format import mode_label


def test_the_air_conditioner_mode_label():
    mode = data.AcMode("AC.ACMode", "Modo", "ACMode.cool", [("ACMode.cool", "Frio"), ("ACMode.dry", "Seco")])
    assert mode_label(mode) == "Frio"
    fan = data.AcMode("AC.FanMode", "Ventilação", "FanMode.auto", [("FanMode.auto", "Auto")])
    assert mode_label(fan) == "Ventilação Auto"
    assert mode_label(data.AcMode("AC.ACMode", "Modo", None, [("ACMode.cool", "Frio")])) == "Modo"
