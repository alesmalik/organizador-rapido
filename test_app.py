"""Pruebas de seguridad con archivos inventados en una carpeta temporal."""

import os
import tempfile
import unittest
from unittest import mock

import app


class PruebasArchivos(unittest.TestCase):
    def setUp(self):
        temporal = tempfile.TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        self.origen = os.path.join(temporal.name, "origen")
        self.destino = os.path.join(temporal.name, "destino")
        os.mkdir(self.origen)
        os.mkdir(self.destino)
        app.historial.clear()

    def crear(self, carpeta, nombre, texto):
        ruta = os.path.join(carpeta, nombre)
        with open(ruta, "w") as f:
            f.write(texto)
        return ruta

    def leer(self, carpeta, nombre):
        with open(os.path.join(carpeta, nombre)) as f:
            return f.read()

    def test_nunca_sobrescribe(self):
        self.crear(self.destino, "kick.wav", "viejo")
        self.crear(self.destino, "kick_1.wav", "viejo 1")
        kick = self.crear(self.origen, "kick.wav", "nuevo")
        app.organizar([kick], self.destino, "mover")
        self.assertEqual(self.leer(self.destino, "kick.wav"), "viejo")
        self.assertEqual(self.leer(self.destino, "kick_1.wav"), "viejo 1")
        self.assertEqual(self.leer(self.destino, "kick_2.wav"), "nuevo")
        self.assertFalse(os.path.exists(kick))

    def test_deshacer_mover_no_pisa_un_archivo_nuevo(self):
        kick = self.crear(self.origen, "kick.wav", "mío")
        app.organizar([kick], self.destino, "mover")
        self.crear(self.origen, "kick.wav", "otro")
        app.deshacer()
        self.assertEqual(self.leer(self.origen, "kick.wav"), "otro")
        self.assertEqual(self.leer(self.origen, "kick_1.wav"), "mío")

    def test_copiar_varios_y_deshacer(self):
        rutas = [self.crear(self.origen, n, n) for n in ("a.wav", "b.txt")]
        app.organizar(rutas, self.destino, "copiar")
        self.assertEqual(sorted(os.listdir(self.destino)), ["a.wav", "b.txt"])
        app.deshacer()
        self.assertEqual(os.listdir(self.destino), [])
        self.assertEqual(sorted(os.listdir(self.origen)), ["a.wav", "b.txt"])

    def test_deshacer_no_borra_una_copia_modificada(self):
        a = self.crear(self.origen, "a.txt", "uno")
        app.organizar([a], self.destino, "copiar")
        self.crear(self.destino, "a.txt", "editado después")
        self.assertTrue(app.deshacer()["errores"])
        self.assertEqual(self.leer(self.destino, "a.txt"), "editado después")

    def test_fallo_al_copiar_conserva_el_original(self):
        a = self.crear(self.origen, "a.wav", "audio")
        with mock.patch("shutil.copyfile", side_effect=OSError("disco lleno")), \
             mock.patch("os.stat", side_effect=self.otro_disco(os.stat)):
            resultado = app.organizar([a], self.destino, "mover")
        self.assertTrue(resultado["errores"])
        self.assertEqual(self.leer(self.origen, "a.wav"), "audio")
        self.assertEqual(os.listdir(self.destino), [])

    def test_mover_entre_discos(self):
        a = self.crear(self.origen, "a.wav", "audio")
        with mock.patch("os.stat", side_effect=self.otro_disco(os.stat)):
            app.organizar([a], self.destino, "mover")
        self.assertEqual(self.leer(self.destino, "a.wav"), "audio")
        self.assertFalse(os.path.exists(a))

    def otro_disco(self, stat_real):
        """Finge que la carpeta destino está en otro disco."""
        def stat(ruta, *args, **kwargs):
            info = stat_real(ruta, *args, **kwargs)
            if ruta == self.destino:
                campos = list(info)
                campos[2] += 1  # st_dev: número de disco
                return os.stat_result(campos)
            return info
        return stat


if __name__ == "__main__":
    unittest.main()
