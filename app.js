// ---------- Referencias al HTML ----------
const catalogo = document.getElementById("catalogo");
const buscador = document.getElementById("buscador");
const contenedorCategorias = document.getElementById("categorias");
const contador = document.getElementById("contador");
const mensaje = document.getElementById("mensaje");
const bannerProducto = document.getElementById("producto-unico");
const textoBanner = document.getElementById("producto-unico-texto");
const botonVerTodo = document.getElementById("ver-todo");
const selectorOrden = document.getElementById("orden");

// ---------- Datos ----------
const URL_PRODUCTOS = "productos.json";
const WHATSAPP = "5492944671384";
const CLAVE_PEDIDO = "pedidoMateverso";

let productos = []; // se llena cuando carga el JSON
let categoriaActiva = "todas"; // categoría elegida en los botones
let seleccion = {}; // variante elegida en cada tarjeta: { slug: "Negro" }
let productoUnico = ""; // slug del producto que viene en el link (?producto=...)
let avisoLink = ""; // aviso si el producto del link ya no existe
let pedido = leerPedido(); // [{ slug, variante, cantidad }]

// ---------- Cargar los productos con fetch ----------
async function cargarProductos() {
  try {
    const respuesta = await fetch(URL_PRODUCTOS);

    if (!respuesta.ok) {
      throw new Error("Error HTTP " + respuesta.status);
    }

    productos = await respuesta.json();
    leerProductoDeLaUrl();
    cargarCategorias();
    mostrarProductos();
    mostrarPedido();
  } catch (error) {
    console.error(error);
    catalogo.innerHTML = "";
    catalogo.removeAttribute("aria-busy");
    contador.textContent = "";
    mensaje.hidden = false;
    mensaje.textContent =
      "No se pudieron cargar los productos. Si abriste el archivo con doble clic, probá con un servidor local (Live Server) o desde la página publicada.";
  }
}

// ---------- Armar los botones de categoría (con reduce) ----------
function cargarCategorias() {
  const categorias = productos.reduce((lista, producto) => {
    if (!lista.includes(producto.categoria)) {
      lista.push(producto.categoria);
    }
    return lista;
  }, []);

  // Si algún producto tiene "verano": true, aparece una sección Verano con todos ellos
  const hayVerano = productos.some((producto) => producto.verano === true);
  // Si algún producto tiene "popular": true, aparece el filtro "Más pedidos"
  const hayPopulares = productos.some((producto) => producto.popular === true);
  // Si algún producto tiene "stock": true, aparece el filtro "Stock inmediato"
  const hayStock = productos.some((producto) => producto.stock === true && !producto.agotado);
  const especiales = [];
  if (hayStock) especiales.push("Stock");
  if (hayPopulares) especiales.push("Populares");
  if (hayVerano) especiales.push("Verano");
  const lista = ["todas", ...especiales, ...categorias];

  const botones = lista.map((categoria) => {
    const textos = { todas: "Todas", Populares: "Más pedidos", Stock: "Stock inmediato" };
    const texto = textos[categoria] || categoria;
    const activo = categoria === categoriaActiva;
    return `<button type="button" class="categoria-boton" data-categoria="${categoria}" aria-pressed="${activo}">${texto}</button>`;
  });

  contenedorCategorias.innerHTML = botones.join("");
}

// ---------- Filtrar según lo que eligió el usuario (con filter) ----------
function filtrarProductos() {
  // Si el link trae un producto puntual, solo se muestra ese
  if (productoUnico) {
    return productos.filter((producto) => producto.slug === productoUnico);
  }

  const texto = buscador.value.trim().toLowerCase();
  const categoria = categoriaActiva;

  const filtrados = productos.filter((producto) => {
    const coincideTexto =
      producto.nombre.toLowerCase().includes(texto) ||
      producto.subcategoria.toLowerCase().includes(texto) ||
      producto.variantes.join(" ").toLowerCase().includes(texto);
    const coincideCategoria =
      categoria === "todas" ||
      producto.categoria === categoria ||
      (categoria === "Verano" && producto.verano === true) ||
      (categoria === "Populares" && producto.popular === true) ||
      (categoria === "Stock" && producto.stock === true && !producto.agotado);

    return coincideTexto && coincideCategoria;
  });

  // Orden elegido por el usuario. Los agotados siempre van al final;
  // en "Orden del catálogo" el resto mantiene su orden (sort es estable).
  const orden = selectorOrden.value;
  return filtrados.sort((a, b) => {
    const agotados = Number(Boolean(a.agotado)) - Number(Boolean(b.agotado));
    if (agotados !== 0) return agotados;
    if (orden === "precio-menor") return a.precio - b.precio;
    if (orden === "precio-mayor") return b.precio - a.precio;
    return 0;
  });
}

// ---------- Dar formato de precio argentino ----------
function formatearPrecio(numero) {
  return numero.toLocaleString("es-AR", {
    style: "currency",
    currency: "ARS",
    maximumFractionDigits: 0,
  });
}

// ---------- Armar el link de WhatsApp de una consulta (con la variante elegida, si hay) ----------
function armarLink(producto, variante) {
  const detalle = variante ? ` (${variante})` : "";
  const consulta = encodeURIComponent(
    `Hola Mateverso! Quiero consultar por: ${producto.nombre}${detalle}`
  );
  return `https://wa.me/${WHATSAPP}?text=${consulta}`;
}

// ---------- Consulta de stock para un producto agotado ----------
function armarLinkStock(producto, variante) {
  const detalle = variante ? ` (${variante})` : "";
  const consulta = encodeURIComponent(
    `Hola Mateverso! Quería saber si va a volver a haber: ${producto.nombre}${detalle}`
  );
  return `https://wa.me/${WHATSAPP}?text=${consulta}`;
}

// ---------- Armar el <img> de una foto (si no existe, se borra y queda el emoji) ----------
function crearImagen(ruta, texto) {
  return `<img src="${ruta}" alt="${texto}" loading="lazy" onerror="this.remove()">`;
}

// ---------- Armar el HTML de una tarjeta ----------
function crearTarjeta(producto) {
  const fotosVariantes = producto.fotosVariantes || {};
  const elegida = seleccion[producto.slug];
  const foto = fotosVariantes[elegida] || producto.foto || `imagenes/${producto.slug}.jpg`;

  // Cada variante es un botón: sirve para elegirla y, si tiene foto, cambia la imagen
  const variantes = producto.variantes
    .map((variante) => {
      const activo = variante === elegida ? " activo" : "";
      return `<button type="button" class="chip${activo}" data-variante="${variante}">${variante}</button>`;
    })
    .join("");

  // Los productos con galería muestran un botón para ver los ejemplos
  const botonGaleria = producto.galeria
    ? `<button type="button" class="boton-galeria" data-galeria="${producto.slug}">
         Ver ${producto.galeria.length} ejemplos
       </button>`
    : "";

  const agotado = producto.agotado === true;

  // Producto agotado: no se agrega al pedido, se puede consultar si va a volver
  const acciones = agotado
    ? `<a class="boton boton-stock enlace-stock" href="${armarLinkStock(producto, elegida)}" target="_blank" rel="noopener noreferrer">
         Consultar si vuelve
       </a>
       <div class="acciones-secundarias">
         <button type="button" class="boton-copiar" data-copiar="${producto.slug}">Copiar link</button>
       </div>`
    : `<button type="button" class="boton boton-agregar" data-agregar="${producto.slug}">
         Agregar al pedido
       </button>
       <div class="acciones-secundarias">
         <a class="enlace-consulta" href="${armarLink(producto, elegida)}" target="_blank" rel="noopener noreferrer">
           Consultar por WhatsApp
         </a>
         <button type="button" class="boton-copiar" data-copiar="${producto.slug}">Copiar link</button>
       </div>`;

  return `
    <article class="tarjeta${agotado ? " agotado" : ""}" data-slug="${producto.slug}">
      <div class="imagen">
        <span aria-hidden="true">🧉</span>
        ${crearImagen(foto, producto.nombre)}
        ${agotado ? `<span class="etiqueta-agotado">Agotado</span>` : ""}
        ${!agotado && producto.popular ? `<span class="etiqueta-popular">Más pedido</span>` : ""}
        ${!agotado && producto.stock ? `<span class="etiqueta-stock">Stock inmediato${textoStockVariantes(producto)}</span>` : ""}
      </div>
      <div class="info">
        <span class="categoria">${producto.subcategoria || producto.categoria}</span>
        <h2>${producto.nombre}</h2>
        <div class="variantes">${variantes}</div>
        ${botonGaleria}
        <p class="precio">${formatearPrecio(producto.precio)}</p>
        <p class="aviso" role="alert" hidden></p>
        ${acciones}
      </div>
    </article>
  `;
}

// ---------- Stock inmediato: si es solo de algunas variantes, se aclaran ----------
function textoStockVariantes(producto) {
  return producto.stockVariantes && producto.stockVariantes.length
    ? `: ${producto.stockVariantes.join(", ")}`
    : "";
}

// ---------- Mostrar en pantalla (con map) ----------
function mostrarProductos() {
  const filtrados = filtrarProductos();
  mostrarBanner();

  catalogo.innerHTML = filtrados.map(crearTarjeta).join("");
  catalogo.removeAttribute("aria-busy");

  contador.textContent =
    filtrados.length === 1
      ? "1 producto"
      : `${filtrados.length} productos`;

  if (filtrados.length === 0) {
    mensaje.hidden = false;
    mensaje.textContent = "No encontramos productos con esos filtros.";
  } else {
    mensaje.hidden = true;
  }
}

// =====================================================
//  LINK DIRECTO A UN PRODUCTO
// =====================================================

// ---------- Leer el link: ?producto=slug&variante=Negro ----------
function leerProductoDeLaUrl() {
  const parametros = new URLSearchParams(window.location.search);
  const slug = parametros.get("producto");
  if (!slug) return;

  const producto = productos.find((p) => p.slug === slug);

  if (!producto) {
    avisoLink = "Ese producto ya no está en el catálogo. Mirá el resto de los productos.";
    return;
  }

  productoUnico = slug;

  const variante = parametros.get("variante");
  if (variante && producto.variantes.includes(variante)) {
    seleccion[slug] = variante;
  }
}

// ---------- Armar el link directo de un producto ----------
// El link que se comparte lleva a la página propia del producto (p/<slug>/),
// que muestra la foto y el nombre al pegarlo en WhatsApp o Instagram.
function armarLinkProducto(slug) {
  const url = new URL("p/" + slug + "/", window.location.href);
  url.search = "";
  url.hash = "";

  if (seleccion[slug]) {
    url.searchParams.set("variante", seleccion[slug]);
  }
  return url.toString();
}

// ---------- Copiar el link al portapapeles ----------
async function copiarLink(url, boton) {
  try {
    await navigator.clipboard.writeText(url);
  } catch (error) {
    // Si el navegador no deja copiar solo, se muestra el link para copiarlo a mano
    window.prompt("Copiá este link:", url);
    return;
  }

  boton.textContent = "Link copiado ✓";
  setTimeout(() => (boton.textContent = "Copiar link"), 1500);
}

// ---------- Cartel de arriba: "Estás viendo un producto" ----------
function mostrarBanner() {
  if (productoUnico) {
    textoBanner.textContent = "Estás viendo un producto puntual.";
    botonVerTodo.hidden = false;
    bannerProducto.hidden = false;
  } else if (avisoLink) {
    textoBanner.textContent = avisoLink;
    botonVerTodo.hidden = true;
    bannerProducto.hidden = false;
  } else {
    bannerProducto.hidden = true;
  }
}

// ---------- Volver al catálogo completo ----------
function salirDeProductoUnico() {
  if (!productoUnico && !avisoLink) return;

  productoUnico = "";
  avisoLink = "";
  window.history.replaceState(null, "", window.location.pathname);
}

botonVerTodo.addEventListener("click", () => {
  salirDeProductoUnico();
  mostrarProductos();
});

// =====================================================
//  PEDIDO (carrito): se guarda en el navegador
// =====================================================

// ---------- Leer y guardar el pedido en localStorage ----------
function leerPedido() {
  try {
    const guardado = JSON.parse(localStorage.getItem(CLAVE_PEDIDO));
    return Array.isArray(guardado) ? guardado : [];
  } catch (error) {
    return []; // si el navegador no deja usar localStorage, se empieza vacío
  }
}

function guardarPedido() {
  try {
    localStorage.setItem(CLAVE_PEDIDO, JSON.stringify(pedido));
  } catch (error) {
    // si no se puede guardar, el pedido igual funciona mientras la página esté abierta
  }
}

// ---------- Agregar un producto (suma 1 si ya estaba con esa variante) ----------
function agregarAlPedido(producto, variante) {
  const existente = pedido.find(
    (item) => item.slug === producto.slug && item.variante === variante
  );

  if (existente) {
    existente.cantidad = Math.min(existente.cantidad + 1, 99);
  } else {
    pedido.push({ slug: producto.slug, variante: variante, cantidad: 1 });
  }

  guardarPedido();
  mostrarPedido();
}

// ---------- Armar la lista del pedido con los datos actuales de cada producto ----------
// Los precios se leen del JSON cada vez, así que si cambian, el pedido se actualiza solo.
function detallarPedido() {
  return pedido
    .map((item) => {
      const producto = productos.find((p) => p.slug === item.slug);
      // Si un producto se agotó o ya no existe, se ignora en el pedido
      return producto && !producto.agotado ? { ...item, producto: producto } : null;
    })
    .filter((item) => item !== null);
}

function calcularTotal(detalle) {
  return detalle.reduce(
    (total, item) => total + item.producto.precio * item.cantidad,
    0
  );
}

// ---------- Referencias del pedido ----------
const botonPedido = document.getElementById("boton-pedido");
const cantidadPedido = document.getElementById("cantidad-pedido");
const totalBoton = document.getElementById("total-boton");
const dialogoPedido = document.getElementById("pedido");
const listaPedido = document.getElementById("pedido-lista");
const totalPedido = document.getElementById("pedido-total");
const enviarPedido = document.getElementById("pedido-enviar");
const vaciarPedido = document.getElementById("pedido-vaciar");

// ---------- Dibujar el pedido ----------
function mostrarPedido() {
  const detalle = detallarPedido();
  const unidades = detalle.reduce((suma, item) => suma + item.cantidad, 0);

  cantidadPedido.textContent = unidades;
  totalBoton.textContent = formatearPrecio(calcularTotal(detalle));
  botonPedido.hidden = unidades === 0 && !dialogoPedido.open;

  if (detalle.length === 0) {
    listaPedido.innerHTML = `<li class="pedido-vacio">Todavía no agregaste productos.</li>`;
    totalPedido.textContent = formatearPrecio(0);
    enviarPedido.setAttribute("aria-disabled", "true");
    enviarPedido.removeAttribute("href");
    vaciarPedido.hidden = true;
    return;
  }

  listaPedido.innerHTML = detalle
    .map((item, indice) => {
      const variante = item.variante ? ` (${item.variante})` : "";
      return `
        <li class="pedido-item">
          <div class="pedido-datos">
            <strong>${item.producto.nombre}${variante}</strong>
            <span>${formatearPrecio(item.producto.precio * item.cantidad)}</span>
          </div>
          <div class="pedido-cantidad">
            <button type="button" data-restar="${indice}" aria-label="Quitar una unidad">−</button>
            <span>${item.cantidad}</span>
            <button type="button" data-sumar="${indice}" aria-label="Sumar una unidad">+</button>
            <button type="button" class="pedido-quitar" data-quitar="${indice}">Quitar</button>
          </div>
        </li>`;
    })
    .join("");

  totalPedido.textContent = formatearPrecio(calcularTotal(detalle));
  enviarPedido.removeAttribute("aria-disabled");
  enviarPedido.href = armarLinkPedido(detalle);
  vaciarPedido.hidden = false;
}

// ---------- Armar el mensaje de WhatsApp con todo el pedido ----------
function armarLinkPedido(detalle) {
  const lineas = detalle.map((item) => {
    const variante = item.variante ? ` (${item.variante})` : "";
    const subtotal = formatearPrecio(item.producto.precio * item.cantidad);
    return `- ${item.cantidad} x ${item.producto.nombre}${variante} - ${subtotal}`;
  });

  const texto = [
    "Hola Mateverso! Quiero hacer este pedido por encargo:",
    "",
    ...lineas,
    "",
    `Total estimado: ${formatearPrecio(calcularTotal(detalle))}`,
    "",
    "¿Cómo coordinamos la entrega?",
  ].join("\n");

  return `https://wa.me/${WHATSAPP}?text=${encodeURIComponent(texto)}`;
}

// ---------- Eventos del pedido ----------
botonPedido.addEventListener("click", () => dialogoPedido.showModal());
document.getElementById("pedido-cerrar").addEventListener("click", () => dialogoPedido.close());

// Al cerrar la ventana, si el pedido quedó vacío se vuelve a esconder el botón
dialogoPedido.addEventListener("close", mostrarPedido);

// Click en el fondo oscuro también cierra
dialogoPedido.addEventListener("click", (evento) => {
  if (evento.target === dialogoPedido) {
    dialogoPedido.close();
  }
});

vaciarPedido.addEventListener("click", () => {
  pedido = [];
  guardarPedido();
  mostrarPedido();
});

// Sumar, restar y quitar productos dentro del pedido
listaPedido.addEventListener("click", (evento) => {
  const detalle = detallarPedido();
  const boton = evento.target.closest("button");
  if (!boton) return;

  const sumar = boton.dataset.sumar;
  const restar = boton.dataset.restar;
  const quitar = boton.dataset.quitar;

  // El índice del detalle puede diferir del de "pedido" si un producto ya no existe
  const buscar = (indice) =>
    pedido.find(
      (item) =>
        item.slug === detalle[indice].slug && item.variante === detalle[indice].variante
    );

  if (sumar !== undefined) {
    const item = buscar(sumar);
    item.cantidad = Math.min(item.cantidad + 1, 99);
  } else if (restar !== undefined) {
    const item = buscar(restar);
    item.cantidad -= 1;
    if (item.cantidad <= 0) pedido = pedido.filter((otro) => otro !== item);
  } else if (quitar !== undefined) {
    const item = buscar(quitar);
    pedido = pedido.filter((otro) => otro !== item);
  } else {
    return;
  }

  guardarPedido();
  mostrarPedido();
});

// =====================================================
//  CLICKS EN EL CATÁLOGO: variantes, agregar y galería
// =====================================================
catalogo.addEventListener("click", (evento) => {
  const chip = evento.target.closest("button.chip");
  const botonAgregar = evento.target.closest("button.boton-agregar");
  const botonGaleria = evento.target.closest("button.boton-galeria");
  const botonCopiar = evento.target.closest("button.boton-copiar");

  if (botonCopiar) {
    copiarLink(armarLinkProducto(botonCopiar.dataset.copiar), botonCopiar);
  }

  // Elegir una variante: cambia la foto (si tiene) y el mensaje de consulta
  if (chip) {
    const tarjeta = chip.closest(".tarjeta");
    const producto = productos.find((p) => p.slug === tarjeta.dataset.slug);
    const variante = chip.dataset.variante;
    const fotosVariantes = producto.fotosVariantes || {};

    seleccion[producto.slug] = variante;

    if (fotosVariantes[variante]) {
      tarjeta.querySelector(".imagen").innerHTML =
        `<span aria-hidden="true">🧉</span>` +
        crearImagen(fotosVariantes[variante], `${producto.nombre} - ${variante}`) +
        (producto.agotado ? `<span class="etiqueta-agotado">Agotado</span>` : "");
    }

    tarjeta.querySelectorAll("button.chip").forEach((otro) => {
      otro.classList.toggle("activo", otro === chip);
    });
    tarjeta.querySelector(".aviso").hidden = true;
    const enlaceConsulta = tarjeta.querySelector(".enlace-consulta");
    const enlaceStock = tarjeta.querySelector(".enlace-stock");
    if (enlaceConsulta) enlaceConsulta.href = armarLink(producto, variante);
    if (enlaceStock) enlaceStock.href = armarLinkStock(producto, variante);
  }

  // Agregar al pedido: si tiene variantes, hay que elegir una antes
  if (botonAgregar) {
    const tarjeta = botonAgregar.closest(".tarjeta");
    const producto = productos.find((p) => p.slug === tarjeta.dataset.slug);
    const variante = seleccion[producto.slug] || "";

    if (producto.variantes.length > 0 && !variante) {
      const aviso = tarjeta.querySelector(".aviso");
      aviso.textContent = "Elegí una variante antes de agregar.";
      aviso.hidden = false;
      return;
    }

    agregarAlPedido(producto, variante);
    botonAgregar.textContent = "Agregado ✓";
    setTimeout(() => (botonAgregar.textContent = "Agregar al pedido"), 1200);
  }

  if (botonGaleria) {
    abrirGaleria(productos.find((p) => p.slug === botonGaleria.dataset.galeria));
  }
});

// ---------- Galería de ejemplos (ventana <dialog>) ----------
const dialogo = document.getElementById("galeria");
const galeriaTitulo = document.getElementById("galeria-titulo");
const galeriaFotos = document.getElementById("galeria-fotos");

function abrirGaleria(producto) {
  galeriaTitulo.textContent = `${producto.nombre} - ejemplos`;
  galeriaFotos.innerHTML = producto.galeria
    .map((ruta, i) => crearImagen(ruta, `Ejemplo de grabado ${i + 1}`))
    .join("");
  dialogo.showModal();
}

document.getElementById("galeria-cerrar").addEventListener("click", () => dialogo.close());

// Click en el fondo oscuro también cierra
dialogo.addEventListener("click", (evento) => {
  if (evento.target === dialogo) {
    dialogo.close();
  }
});

// ---------- Eventos: se vuelve a filtrar cada vez que el usuario cambia algo ----------
buscador.addEventListener("input", () => {
  salirDeProductoUnico();
  mostrarProductos();
});
selectorOrden.addEventListener("change", () => {
  salirDeProductoUnico();
  mostrarProductos();
});
contenedorCategorias.addEventListener("click", (evento) => {
  const boton = evento.target.closest("button.categoria-boton");
  if (!boton) return;

  salirDeProductoUnico();
  categoriaActiva = boton.dataset.categoria;
  contenedorCategorias.querySelectorAll("button").forEach((otro) => {
    otro.setAttribute("aria-pressed", otro === boton);
  });
  mostrarProductos();
});

// ---------- Arranque ----------
cargarProductos();
