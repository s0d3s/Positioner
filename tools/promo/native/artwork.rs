//! Off-screen scenes with caller-owned artwork. No Shell backend or desktop worker.
use crate::{errors::map_desktop_error, scene::PyCanvas, spec::specs_from_any};
use pyo3::{exceptions::PyValueError, prelude::*, types::PyBytes};
use rdi_core::{IconBitmap, Point, Scene, SceneIcon, SceneRenderer, scene::EvaluatedScene};
use std::collections::HashMap;

#[pyclass(unsendable, name = "ArtworkScene")]
pub struct ArtworkScene {
    scene: EvaluatedScene,
    renderer: rdi_platform_windows::ArtworkRenderer,
}

#[pymethods]
impl ArtworkScene {
    #[new]
    #[pyo3(signature = (canvas, specs, origins, artwork, *, warp=false))]
    fn new(
        canvas: PyCanvas,
        specs: &Bound<'_, PyAny>,
        mut origins: HashMap<String, (i32, i32)>,
        mut artwork: HashMap<String, Vec<u8>>,
        warp: bool,
    ) -> PyResult<Self> {
        let canvas = canvas.inner;
        let size = (canvas.icon_size as f32 * canvas.dpi_scale).round() as u32;
        let mut icons = Vec::new();
        for animation in specs_from_any(specs)? {
            let key = animation.id.as_str();
            let (x, y) = origins.remove(key).ok_or_else(|| {
                PyValueError::new_err(format!("Missing or duplicate origin: {key}"))
            })?;
            icons.push(SceneIcon {
                origin: Point::new(x, y),
                animation,
            });
        }
        if icons.is_empty() || !origins.is_empty() {
            return Err(PyValueError::new_err(
                "Expected one origin per artwork spec",
            ));
        }
        let scene = EvaluatedScene::new(Scene {
            canvas,
            icons,
            render_options: Default::default(),
        })
        .map_err(map_desktop_error)?;
        let mut plans = scene.plans();
        for plan in &mut plans {
            let key = plan.id.as_str();
            let pixels = artwork
                .remove(key)
                .ok_or_else(|| PyValueError::new_err(format!("Missing artwork: {key}")))?;
            if pixels.len() != (size * size * 4) as usize
                || pixels
                    .chunks_exact(4)
                    .any(|p| p[..3].iter().any(|&c| c > p[3]))
            {
                return Err(PyValueError::new_err(format!(
                    "Expected {size}x{size} premultiplied BGRA artwork: {key}"
                )));
            }
            plan.size_px = (size, size);
            plan.image = Some(IconBitmap {
                width: size,
                height: size,
                stride: size * 4,
                pixels,
            });
        }
        if !artwork.is_empty() {
            return Err(PyValueError::new_err("Artwork without an animation spec"));
        }
        let renderer = rdi_platform_windows::ArtworkRenderer::with_driver(canvas, &plans, warp)
            .map_err(map_desktop_error)?;
        Ok(Self { scene, renderer })
    }

    #[getter]
    fn duration(&self) -> f64 {
        self.scene.duration
    }

    fn render_at<'py>(&mut self, py: Python<'py>, seconds: f64) -> PyResult<Bound<'py, PyBytes>> {
        let frame = self.scene.sample(seconds).map_err(map_desktop_error)?;
        let captured = self
            .renderer
            .render(&frame, seconds)
            .map_err(map_desktop_error)?;
        Ok(PyBytes::new(py, &captured.pixels))
    }
}
