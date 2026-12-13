from mylinux import APP_ID, NAME
from mylinux.design import areas, style
from mylinux.features import FEATURES, find


def test_every_feature_lives_in_exactly_one_place():
    places = [section_id for area in areas.AREAS for section_id in area.section_ids] + areas.inner_ids()
    assert sorted(places) == sorted(f.id for f in FEATURES)
    assert len(places) == len(set(places))


def test_the_seven_areas_and_settings_apart():
    assert [a.title for a in areas.AREAS] == ["Início", "PC", "Casa", "Trabalho", "Servidores", "Visual", "Acesso"]
    assert [a.id for a in areas.AREAS] == ["home", "pc", "smarthome", "work", "servers", "visual", "access"]
    assert len(areas.AREAS) <= 8 and areas.SETTINGS.id == "settings"
    assert areas.area("settings") is areas.SETTINGS and areas.area("missing") is None


def test_where_each_feature_lives():
    by_id = {a.id: a.section_ids for a in areas.AREAS}
    assert by_id["home"] == ("home",)
    assert by_id["pc"] == ("monitor", "status", "routines", "screen", "transfer")
    assert by_id["smarthome"] == ("smarthome", "alexa_bridge")
    assert by_id["work"] == ("today", "claude")
    assert by_id["servers"] == ("servers", "downloads")
    assert by_id["visual"] == ("looks", "theme", "bar", "widgets", "wallpapers", "webapps")
    assert by_id["access"] == ("remote", "ask")
    sections = {s.id: s for a in areas.AREAS for s in a.sections}
    assert (sections["bar"].name, sections["bar"].inner) == ("Barra", (("dock", "Dock"),))
    assert (sections["wallpapers"].name, sections["wallpapers"].inner) == (
        "Galeria", (("mural", "Por monitor"), ("aura", "Vivo")))


def test_place_of_each_feature_id():
    assert areas.place("downloads")[:2] == (areas.area("servers"), "downloads")
    area, section, inner = areas.place("mural")
    assert (area.id, section, inner) == ("visual", "wallpapers", "mural")
    area, section, inner = areas.place("aura")
    assert (area.id, section, inner) == ("visual", "wallpapers", "aura")
    area, section, inner = areas.place("dock")
    assert (area.id, section, inner) == ("visual", "bar", "dock")
    assert areas.place("monitor")[0].id == "pc"
    assert areas.place("smarthome")[:2] == (areas.area("smarthome"), "smarthome")
    assert areas.place("settings")[0] is areas.SETTINGS
    assert areas.place("missing") is None


def test_every_section_icon_is_drawn():
    from mylinux.design import icons

    for area in (*areas.AREAS, areas.SETTINGS):
        assert icons.shapes(area.icon), area.id
        for section in area.sections:
            assert icons.shapes(section.icon), section.id


def test_name_and_app_id():
    assert NAME == "MyLinux"
    assert APP_ID == "io.github.emersonlimaa.MyLinux"
    assert find("home").module == "mylinux.home" and find("inicio") is None


def test_short_motion_without_spinning():
    assert "rotate" not in style.CSS and "perspective" not in style.CSS
    assert "conic-gradient" not in style.CSS
