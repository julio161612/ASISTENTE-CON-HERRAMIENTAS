from herramientas import anadir_tarea, borrar_tarea, cargar_tareas


def test_ids_no_se_repiten_tras_borrar(tmp_path):
    ruta = tmp_path / "tareas.json"

    anadir_tarea("A", ruta)  # id 1
    anadir_tarea("B", ruta)  # id 2
    anadir_tarea("C", ruta)  # id 3

    borrar_tarea(3, ruta)  # quedan 1 y 2
    assert anadir_tarea("D", ruta) == "Tarea 3 añadida: D"

    borrar_tarea(2, ruta)  # quedan 1 y 3
    assert anadir_tarea("E", ruta) == "Tarea 4 añadida: E"  # no repite el 3

    ids = [tarea["id"] for tarea in cargar_tareas(ruta)]
    assert ids == [1, 3, 4]
