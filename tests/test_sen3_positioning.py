import unittest

from shizuru.engines.phyre.sen3.sen3_positioning import CharacterCell, ViewportTransform, character_cells


class Sen3PositioningTests(unittest.TestCase):
    def test_measured_runs_at_1080p_and_720p(self):
        # Synthetic text with the measured page's three 11-code-point lines.
        page = "\n".join(["あ" * 11] * 3)
        desktop_midpoints = (
            ((397.5, 94), (505.5, 95), (613.5, 94.5)),
            ((397, 125), (506, 125), (613.5, 125)),
            ((398, 155.5), (505, 154.5), (613.5, 155)),
        )
        ink_rows = ((81, 109), (126, 156), (172, 201))
        full = ViewportTransform((1920, 1080), (0, 0), full_client=True)
        window = ViewportTransform((1280, 720), (8, 31), full_client=True)

        for line, y in enumerate((75, 121, 167)):
            indices = range(line * 12, line * 12 + 11)
            native = character_cells(
                page, origin=(540, y), advances=[32.375] * 11, height=42,
                char_indices=indices,
            )
            self.assertEqual([cell.char_index for cell in native], list(indices))
            self.assertEqual(full.to_client(native[0].left, native[0].top), (540, y))
            self.assertEqual(full.to_client(native[-1].right, native[-1].bottom), (896.125, y + 42))
            self.assertLessEqual(native[0].top, ink_rows[line][0])
            self.assertLess(ink_rows[line][1], native[0].bottom)
            self.assertEqual(full.to_native(540, y), (540, y))
            self.assertEqual(full.hit_test(native, 572.375, y), indices[1])

            smaller = character_cells(
                page, origin=(569, y), advances=[32.375] * 11, height=42,
                char_indices=indices,
            )
            client_x, client_y = window.to_client(smaller[0].left, smaller[0].top)
            self.assertAlmostEqual(client_x, 379.3333333333)
            self.assertAlmostEqual(client_y, (50, 80.6666666667, 111.3333333333)[line])
            for column, midpoint in zip((0, 5, 10), desktop_midpoints[line]):
                cell = smaller[column]
                left, top = window.to_desktop(cell.left, cell.top)
                right, bottom = window.to_desktop(cell.right, cell.bottom)
                self.assertAlmostEqual(left, (387.3333333333, 495.25, 603.1666666667)[column // 5])
                self.assertAlmostEqual(right - left, 21.5833333333)
                self.assertAlmostEqual(bottom - top, 28)
                self.assertTrue(left <= midpoint[0] < right and top <= midpoint[1] < bottom)
                x, native_y = window.to_native(left, top)
                self.assertAlmostEqual(x, cell.left)
                self.assertAlmostEqual(native_y, cell.top)
                self.assertEqual(window.hit_test(smaller, *midpoint), cell.char_index)
                self.assertEqual(window.hit_test(smaller, left, top), cell.char_index)

    def test_desktop_hit_test_gaps_client_edges_and_overlaps(self):
        viewport = ViewportTransform((1280, 720), (-1280, -31), full_client=True)
        page = "字字\n次"
        first = character_cells(page, origin=(569, 75), advances=(32.375, 32.375),
                                height=42, char_indices=(0, 1))
        second = character_cells(page, origin=(569, 121), advances=(32.375,),
                                 height=42, char_indices=(3,))
        cells = first + second
        self.assertEqual(viewport.to_native(-1280, -31), (0, 0))
        for point, expected in (
            ((569, 75), 0), ((601.375, 75), 1), ((633.75, 75), None),
            ((569, 117), None), ((569, 119), None), ((569, 121), 3),
        ):
            with self.subTest(point=point):
                self.assertEqual(viewport.hit_test(cells, *viewport.to_desktop(*point)), expected)

        edge_cells = (CharacterCell(0, -1, -1, 1921, 1081),)
        self.assertEqual(viewport.hit_test(edge_cells, -1280, -31), 0)
        for x, y in ((-1281, 0), (0, 0), (-100, -32), (-100, 689)):
            self.assertIsNone(viewport.hit_test(edge_cells, x, y))

        overlap = CharacterCell(4, 580, 80, 590, 90)
        desktop_overlap = viewport.to_desktop(585, 85)
        self.assertIsNone(viewport.hit_test(cells + (overlap,), *desktop_overlap))
        self.assertIsNone(viewport.hit_test((overlap,) + cells, *desktop_overlap))

    def test_inverse_and_hit_test_reject_nonfinite_desktop_points(self):
        viewport = ViewportTransform((1280, 720), (8, 31), full_client=True)
        for point in ((float("nan"), 0), (0, float("inf")), (float("-inf"), 0)):
            with self.subTest(point=point):
                with self.assertRaises(ValueError):
                    viewport.to_native(*point)
                with self.assertRaises(ValueError):
                    viewport.hit_test((), *point)

    def test_indices_are_code_points_in_the_decoded_page(self):
        page = "𠮷字\n次"
        cells = character_cells(
            page, origin=(1, 2), advances=(3, 3), height=4, char_indices=(0, 1),
        )
        self.assertEqual([(page[cell.char_index], cell.left) for cell in cells], [("𠮷", 1), ("字", 4)])
        next_run = character_cells(
            page, origin=(1, 8), advances=(3,), height=4, char_indices=(3,),
        )
        self.assertEqual(page[next_run[0].char_index], "次")

    def test_rejects_invalid_cells(self):
        page = "字\n\u200b次"
        for indices, advances in (
            ((1,), (4,)), ((2,), (4,)), ((4,), (4,)), ((-1,), (4,)),
            ((0, 0), (4, 4)), ((3, 0), (4, 4)), ((0,), ()),
            ((0,), (0,)), ((0,), (-1,)), ((0,), (float("inf"),)),
        ):
            with self.subTest(indices=indices, advances=advances), self.assertRaises(ValueError):
                character_cells(page, origin=(0, 0), advances=advances, height=4, char_indices=indices)
        for origin, height in (((float("nan"), 0), 4), ((0, 0), 0), ((0, 0), float("inf"))):
            with self.subTest(origin=origin, height=height), self.assertRaises(ValueError):
                character_cells(page, origin=origin, advances=(4,), height=height, char_indices=(0,))

    def test_rejects_unsupported_viewport_geometry(self):
        for size, origin, full_client in (
            ((1280, 800), (8, 31), True), ((1280, 720), (8, 31), False),
            ((0, 0), (8, 31), True), ((-1280, -720), (8, 31), True),
            ((1280, 720), (8.5, 31), True),
        ):
            with self.subTest(size=size, origin=origin, full_client=full_client), self.assertRaises(ValueError):
                ViewportTransform(size, origin, full_client=full_client)
        transform = ViewportTransform((1280, 720), (-1280, 31), full_client=True)
        self.assertEqual(transform.to_desktop(0, 0), (-1280, 31))
        with self.assertRaises(ValueError):
            transform.to_client(float("inf"), 0)
