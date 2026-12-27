"use strict";
const $ = (s) => document.querySelector(s);
const state = { token: "", preview: null, stage: 0,
                orders: [], pendingSignup: null, menuMaxPrice: null };

// All server text goes in through textContent, never innerHTML.
function el(tag, props = {}, ...kids) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...kids.filter((k) => k !== null && k !== undefined));
  return node;
}
const money = (n) => "₹" + Number(n).toLocaleString("en-IN");
function alertUser(text) {
  $("#alert").textContent = text || "";
  $("#alert").hidden = !text;
}
function detailText(data, status) {
  const d = data && data.detail;
  if (Array.isArray(d)) return d.map((x) => x.msg).join("; ");
  if (d) return d;
  return status === 502 ? "The backend is not reachable. Is it running on port 8000?"
                        : `Request failed (HTTP ${status})`;
}
async function send(path, options) {
  try { return await fetch(path, options); }
  catch { throw new Error("Cannot reach the Genie web server. Is serve.py running?"); }
}
// The backend keeps users in memory, so a restart invalidates every token.
function expired() {
  state.token = "";
  sessionStorage.removeItem("genie");
  $("#order-dialog").close();
  $("#app").hidden = true;
  $("#signout").hidden = true;
  $("#connect").hidden = false;
  $("#who").textContent = "Not connected";
  $("#messages").replaceChildren();
  $("#orders").replaceChildren();
  state.orders = [];
}

async function api(path, { method = "GET", body } = {}) {
  const headers = {};
  if (state.token) headers.Authorization = "Bearer " + state.token;
  if (body) headers["Content-Type"] = "application/json";
  const res = await send(path, { method, headers, body: body && JSON.stringify(body) });
  const data = await res.json().catch(() => null);
  if (!res.ok) {
    const error = new Error(detailText(data, res.status));
    error.status = res.status;
    // A 401 from login means wrong password, not an expired session.
    if (res.status === 401 && state.token) expired();
    throw error;
  }
  return data;
}

// ---- Authenticated backend operations ----
// Browser UI uses same-origin REST endpoints. The Genie agent continues to use
// the authenticated MCP client server-side through /api/chat; this avoids
// coupling signup/login to a browser-side MCP streaming connection.
async function tool(name, args = {}) {
  const started = performance.now();
  const head = el("summary", { textContent: `${name} — running…` });
  const out = el("pre", { textContent: "arguments: " + JSON.stringify(args) });
  const box = el("details", {}, head, out);
  $("#log").prepend(el("li", {}, box));
  const finish = (ok, value) => {
    head.textContent = `${name} — ${ok ? "ok" : "failed"} · ${Math.round(performance.now() - started)} ms`;
    box.classList.toggle("fail", !ok);
    out.textContent += "\nresult: " + (typeof value === "string" ? value : JSON.stringify(value, null, 2));
  };

  try {
    let result;
    switch (name) {
      case "view_cart":
        result = await api("/api/cart");
        break;
      case "add_to_cart":
        result = await api("/api/cart/add", { method: "POST", body: args });
        break;
      case "update_cart_quantity":
        result = await api("/api/cart/quantity", { method: "PATCH", body: args });
        break;
      case "remove_from_cart":
        result = await api("/api/cart/remove", { method: "POST", body: args });
        break;
      case "preview_order":
        result = await api("/api/orders/preview", { method: "POST", body: {} });
        break;
      case "place_order":
        result = await api("/api/orders/place", {
          method: "POST",
          body: { confirmation_id: args.confirmation_id, explicit_confirmation: true }
        });
        break;
      case "track_order":
        result = await api(`/api/orders/${encodeURIComponent(args.order_id)}`);
        break;
      case "cancel_order":
        result = await api(`/api/orders/${encodeURIComponent(args.order_id)}/cancel`, { method: "POST", body: {} });
        break;
      default:
        throw new Error(`Unsupported backend operation: ${name}`);
    }
    if (result && result.success === false) {
      throw new Error(result.error || result.message || "Operation was rejected.");
    }
    finish(true, result);
    return result;
  } catch (error) {
    finish(false, error.message);
    throw error;
  }
}

async function guard(fn, button) {
  alertUser("");
  if (button) { button.disabled = true; button.setAttribute("aria-busy", "true"); }
  try { await fn(); }
  catch (error) { alertUser(error.message); }
  finally { if (button) { button.disabled = false; button.removeAttribute("aria-busy"); } }
}

// ---- session ----
async function start(token, label) {
  state.token = token;
  try { await refreshCart(); }           // proves the token works
  catch (error) { state.token = ""; throw error; }
  sessionStorage.setItem("genie", JSON.stringify({ token, label, orders: state.orders }));
  $("#who").textContent = label;
  $("#connect").hidden = true;
  $("#app").hidden = false;
  $("#signout").hidden = false;
}
function signOut() {
  sessionStorage.removeItem("genie");
  location.reload();
}
function remember() {
  const saved = JSON.parse(sessionStorage.getItem("genie") || "{}");
  sessionStorage.setItem("genie", JSON.stringify({ ...saved, orders: state.orders }));
}
async function enter(data, label) {
  const city = data.profile?.city || "Bengaluru";
  const displayName = label || data.name || data.user_id;
  sessionStorage.setItem("genie-city", city);
  await start(data.token, `${displayName} · ${city}`);
  $("#search").elements.city.value = city;
  document.querySelectorAll("#connect input[type=password]").forEach((i) => { i.value = ""; });
}

function readDeliveryLocation(form, { requireAddress = false } = {}) {
  const f = new FormData(form);
  const address = String(f.get("address") || "").trim();
  const latRaw = String(f.get("lat") || "").trim();
  const lonRaw = String(f.get("lon") || "").trim();

  if (requireAddress && !address) {
    throw new Error("Please enter your delivery address.");
  }
  if (Boolean(latRaw) !== Boolean(lonRaw)) {
    throw new Error("Enter both latitude and longitude, or leave both empty.");
  }

  let latitude = null;
  let longitude = null;

  if (latRaw && lonRaw) {
    latitude = Number(latRaw);
    longitude = Number(lonRaw);

    if (!Number.isFinite(latitude) || latitude < -90 || latitude > 90) {
      throw new Error("Latitude must be between -90 and 90.");
    }
    if (!Number.isFinite(longitude) || longitude < -180 || longitude > 180) {
      throw new Error("Longitude must be between -180 and 180.");
    }
  }

  return {
    address: address || null,
    delivery_latitude: latitude,
    delivery_longitude: longitude
  };
}

function createDeliveryFields({ address = "", latitude = "", longitude = "", requiredAddress = false } = {}) {
  const wrap = el("div", { className: "address-form" });

  const addressInput = el("input", {
    name: "address",
    type: "text",
    maxlength: 500,
    required: requiredAddress,
    autocomplete: "street-address",
    placeholder: "House no, street, area",
    value: address
  });

  const latitudeInput = el("input", {
    name: "lat",
    type: "number",
    min: -90,
    max: 90,
    step: "any",
    placeholder: "e.g. 11.0168",
    value: latitude
  });

  const longitudeInput = el("input", {
    name: "lon",
    type: "number",
    min: -180,
    max: 180,
    step: "any",
    placeholder: "e.g. 76.9558",
    value: longitude
  });

  wrap.append(
    el("label", {}, requiredAddress ? "Delivery address (required)" : "Delivery address (optional)", addressInput),
    el("label", {}, "Delivery latitude (optional)", latitudeInput),
    el("label", {}, "Delivery longitude (optional)", longitudeInput)
  );

  return wrap;
}

function showProfileSetup(data, name) {
  state.pendingSignup = { data, name };
  state.token = data.token;
  $("#connect-title").textContent = "Complete your food profile";
  $("#login").hidden = true;
  $("#new-session").hidden = true;
  $("#signup-heading").hidden = true;
  $("#test-session-wrap").hidden = true;
  $("#use-token").hidden = true;
  $("#profile-setup").hidden = false;
  $("#profile-setup").elements.city.value = data.profile?.city || "Bengaluru";

  const profileForm = $("#profile-setup");
  profileForm.querySelector("[data-delivery-fields='signup']")?.remove();
  const locationFields = createDeliveryFields();
  locationFields.dataset.deliveryFields = "signup";
  const submitButton = profileForm.querySelector('button[type="submit"], input[type="submit"]');
  if (submitButton) profileForm.insertBefore(locationFields, submitButton);
  else profileForm.append(locationFields);
  alertUser("Account created successfully. Add your food preferences to continue.");
}
async function finishProfileSetup() {
  const pending = state.pendingSignup;
  if (!pending) throw new Error("Your signup session is missing. Please log in again.");
  const f = new FormData($("#profile-setup"));
  const profile = {
    city: f.get("city").trim(),
    diet: f.get("diet"),
    allergens: f.get("allergens").split(",").map((a) => a.trim()).filter(Boolean),
    budget: Number(f.get("budget")),
    ...readDeliveryLocation($("#profile-setup"))
  };
  if (!profile.city) throw new Error("Please enter your city.");
  if (!Number.isFinite(profile.budget) || profile.budget < 0) throw new Error("Please enter a valid budget.");
  const result = await api("/api/profile", { method: "PATCH", body: profile });
  pending.data.profile = result.profile;
  state.pendingSignup = null;
  alertUser("");
  await enter(pending.data, pending.name);
}
$("#login").addEventListener("submit", (e) => {
  e.preventDefault();
  const f = new FormData(e.target);
  guard(async () => {
    const email = f.get("email").trim();
    const data = await api("/api/auth/login", { method: "POST",
      body: { email, password: f.get("password") } });
    await enter(data, data.name || email);
  }, e.submitter);
});
$("#new-session").addEventListener("submit", (e) => {
  e.preventDefault();
  const f = new FormData(e.target);
  guard(async () => {
    const name = f.get("name").trim();
    const email = f.get("email").trim();
    const password = f.get("password");
    const confirmPassword = f.get("confirm_password");
    if (!name) throw new Error("Please enter your name.");
    if (password.length < 8) throw new Error("Password must contain at least 8 characters.");
    if (password !== confirmPassword) throw new Error("Passwords do not match.");
    const data = await api("/api/auth/signup", {
      method: "POST", body: { name, email, password }
    });
    showProfileSetup(data, data.name || name);
  }, e.submitter);
});
$("#profile-setup").addEventListener("submit", (e) => {
  e.preventDefault();
  guard(finishProfileSetup, e.submitter);
});
$("#skip-profile").addEventListener("click", (e) => guard(async () => {
  const pending = state.pendingSignup;
  if (!pending) throw new Error("Your signup session is missing. Please log in again.");
  state.pendingSignup = null;
  alertUser("");
  await enter(pending.data, pending.name);
}, e.currentTarget));
$("#test-session").addEventListener("submit", (e) => {
  e.preventDefault();
  const f = new FormData(e.target);
  guard(async () => {
    const profile = {
      city: f.get("city").trim(), diet: f.get("diet"), budget: Number(f.get("budget") || 0),
      allergens: f.get("allergens").split(",").map((a) => a.trim()).filter(Boolean),
      ...readDeliveryLocation(e.target)
    };
    await enter(await api("/api/eval/token", { method: "POST", body: profile }));
  }, e.submitter);
});
$("#use-token").addEventListener("submit", (e) => {
  e.preventDefault();
  sessionStorage.removeItem("genie-city");
  guard(() => start(new FormData(e.target).get("token").trim(), "Signed in with token"), e.submitter);
});
$("#signout").onclick = signOut;

// ---- chat ----
// /api/chat answers HTTP 200 even when the agent fails, so match its fallback texts.
const AGENT_FAILURES = ["The request could not be completed", "Gemini is temporarily",
  "Something went wrong", "An unexpected error", "I couldn't process your request"];
function showReply(node, text) {
  // Repairs mis-encoded symbols that the backend source sends.
  const clean = String(text).replaceAll("â‚¹", "₹").replaceAll("Ã—", "×").replaceAll("â€”", "—");
  node.className = "msg " + (AGENT_FAILURES.some((p) => clean.startsWith(p)) ? "error" : "bot");
  node.replaceChildren(...clean.split(/\*\*(.+?)\*\*/g).map((part, i) =>
    i % 2 ? el("strong", { textContent: part }) : part));
}
function bubble(text, kind) {
  const node = el("div", { className: "msg " + kind, textContent: text });
  $("#messages").append(node);
  node.scrollIntoView({ block: "nearest" });
  return node;
}
$("#chat-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const input = e.target.elements.message;
  const message = input.value.trim();
  if (!message) return;
  input.value = "";
  bubble(message, "user");
  const wait = bubble("Genie is working…", "wait");
  e.submitter && (e.submitter.disabled = true);
  input.disabled = true;
  try {
    const data = await api("/api/chat", { method: "POST", body: { message } });
    showReply(wait, data.response);
  } catch (error) {
    wait.className = "msg error";
    wait.textContent = "Chat failed: " + error.message;
  } finally {
    e.submitter && (e.submitter.disabled = false);
    input.disabled = false;
    input.focus();
    if (state.token) refreshCart().catch((error) => alertUser(error.message));
  }
});

// ---- menu ----
$("#search").addEventListener("submit", (e) => {
  e.preventDefault();
  const f = new FormData(e.target);
  guard(async () => {
    const query = new URLSearchParams();
    const city = (f.get("city") || "").trim();
    const cuisine = (f.get("cuisine") || "").trim();
    const wanted = (f.get("name") || "").trim().toLowerCase();
    const rawMaxPrice = (f.get("max_price") || "").trim();

    if (city) query.set("city", city);
    // "any" and "all" are placeholders, not literal cuisine names.
    if (cuisine && !["any", "all", "*"].includes(cuisine.toLowerCase())) {
      query.set("cuisine", cuisine);
    }
    state.menuMaxPrice = null;
    if (rawMaxPrice) {
      const maxPrice = Number(rawMaxPrice);
      if (!Number.isFinite(maxPrice) || maxPrice <= 0) {
        throw new Error("Maximum dish price must be a number greater than ₹0.");
      }
      state.menuMaxPrice = maxPrice;
    }

    const list = (await api("/api/restaurants?" + query))
      .filter((r) => String(r.name || "").toLowerCase().includes(wanted));
    const select = $("#restaurants");
    $("#menu").replaceChildren();
    select.replaceChildren(el("option", { value: "", textContent:
        list.length ? `Choose a restaurant (${list.length})` : "No restaurants found — check the city or clear cuisine/name filters." }),
      ...list.map((r) => el("option", { value: r.id, textContent: `${r.name} · ${r.cuisine} · ★${r.rating}` })));
    select.hidden = false;
  }, e.submitter);
});
$("#restaurants").onchange = (e) => guard(async () => {
  $("#menu").replaceChildren();
  if (!e.target.value) return;
  $("#menu").append(el("li", { textContent: "Loading menu…" }));
  let dishes;
  try { dishes = await api(`/api/restaurants/${encodeURIComponent(e.target.value)}/menu`); }
  finally { $("#menu").replaceChildren(); }
  if (state.menuMaxPrice !== null) {
    dishes = dishes.filter((dish) => Number(dish.price) <= state.menuMaxPrice);
  }
  if (!dishes.length) {
    const message = state.menuMaxPrice === null
      ? "No dishes match your food profile at this restaurant."
      : `No dishes at or below ₹${state.menuMaxPrice} match your profile. Try a higher price limit.`;
    $("#menu").append(el("li", { textContent: message }));
  }
  for (const d of dishes) {
    const add = el("button", { className: "ghost", textContent: "Add" });
    add.onclick = () => guard(async () => {
      await tool("add_to_cart", { dish_id: d.id, quantity: 1 });
      await refreshCart();
    }, add);
    $("#menu").append(el("li", {},
      el("div", {}, d.name, el("div", { className: "meta", textContent: `${money(d.price)} · ${d.veg_type}` })), add));
  }
});

// ---- cart ----
async function refreshCart() {
  const cart = await tool("view_cart");
  const items = cart.items || [];
  $("#total").textContent = money(cart.total);
  $("#preview").disabled = !items.length;
  $("#cart").replaceChildren(...(items.length ? items.map(cartRow) : [el("li", { textContent: "Your cart is empty." })]));
}
function cartRow(item) {
  const change = (name, args) => (e) => guard(async () => {
    try { await tool(name, args); } finally { await refreshCart(); }
  }, e.target);
  const less = el("button", { className: "ghost", textContent: "−", ariaLabel: "Decrease quantity",
                              disabled: item.quantity <= 1 });
  const more = el("button", { className: "ghost", textContent: "+", ariaLabel: "Increase quantity" });
  const remove = el("button", { className: "ghost", textContent: "Remove" });
  less.onclick = change("update_cart_quantity", { dish_id: item.dish_id, quantity: item.quantity - 1 });
  more.onclick = change("update_cart_quantity", { dish_id: item.dish_id, quantity: item.quantity + 1 });
  remove.onclick = change("remove_from_cart", { dish_id: item.dish_id });
  return el("li", {},
    el("div", {}, item.name || item.dish_id, el("div", { className: "meta",
      textContent: `${money(item.price)} × ${item.quantity} = ${money(item.price * item.quantity)}` })),
    el("div", { className: "qty" }, less, el("span", { textContent: item.quantity }), more, remove));
}
$("#refresh-cart").onclick = (e) => guard(refreshCart, e.target);

// ---- preview and confirmation ----
function dialogError(text) {
  $("#dialog-error").textContent = text || "";
  $("#dialog-error").hidden = !text;
}
function renderPreview(p) {
  state.stage = 1;
  dialogError("");
  $("#dialog-title").textContent = "Order preview";
  const eta = p.delivery_eta_minutes == null ? "Not available" : `${p.delivery_eta_minutes} minutes`;
  const content = [
    el("ul", { className: "rows" }, ...p.items.map((i) => el("li", {},
      el("div", { textContent: `${i.name || i.dish_id} × ${i.quantity}` }),
      el("div", { textContent: money(i.price * i.quantity) })))),
    el("dl", {},
      el("dt", { textContent: "Restaurant" }), el("dd", { textContent: p.restaurant }),
      el("dt", { textContent: "Total" }), el("dd", { textContent: money(p.total) }),
      el("dt", { textContent: "Deliver to" }), el("dd", { textContent: p.delivery_address || "Address needed before placing order" }),
      el("dt", { textContent: "ETA" }), el("dd", { textContent: eta }),
      el("dt", { textContent: "Confirmation ID" }), el("dd", { textContent: p.confirmation_id })),
    el("p", { className: "hint", textContent: p.message })
  ];
  if (!p.delivery_address || p.delivery_eta_minutes == null) {
    const form = el("form", { className: "address-form" });
    const locationFields = createDeliveryFields({
      address: p.delivery_address || "",
      requiredAddress: true
    });
    const save = el("button", { textContent: "Save delivery location & refresh preview" });

    form.append(locationFields, save);
    form.addEventListener("submit", (e) => {
      e.preventDefault();
      guard(async () => {
        const location = readDeliveryLocation(form, { requireAddress: true });
        await api("/api/profile", { method: "PATCH", body: location });
        state.preview = await tool("preview_order");
        renderPreview(state.preview);
      }, save);
    });
    content.push(form);
  }
  $("#dialog-body").replaceChildren(...content);
  const ok = $("#dialog-confirm");
  ok.textContent = p.is_high_value ? "Continue" : `Place order · ${money(p.total)}`;
  ok.disabled = !p.delivery_address;
}
function renderSecondStep(p) {
  state.stage = 2;
  dialogError("");
  $("#dialog-title").textContent = "Second confirmation";
  const box = el("input", { type: "checkbox", id: "agree" });
  box.className = "dialog-checkbox";
  box.onchange = () => { $("#dialog-confirm").disabled = !box.checked; };
  $("#dialog-body").replaceChildren(el("div", { className: "warn" },
    el("p", { textContent: `This order is ${money(p.total)}, above ₹2,000.` }),
    el("label", {}, box, ` I confirm I want to pay ${money(p.total)}.`)));
  $("#dialog-confirm").textContent = `Yes, place ${money(p.total)} order`;
  $("#dialog-confirm").disabled = true;
}
$("#preview").onclick = (e) => guard(async () => {
  state.preview = await tool("preview_order");
  renderPreview(state.preview);
  $("#order-dialog").showModal();
}, e.target);
$("#dialog-cancel").onclick = () => $("#order-dialog").close();
$("#order-dialog").addEventListener("close", () => { state.preview = null; state.stage = 0; });
$("#dialog-confirm").onclick = async () => {
  const p = state.preview;
  if (!p) return;
  if (p.is_high_value && state.stage === 1) return renderSecondStep(p);
  const ok = $("#dialog-confirm");
  const label = ok.textContent;
  ok.disabled = true;
  ok.textContent = "Placing…";
  dialogError("");
  try {
    if (p.is_high_value && state.stage === 2) {
      await api("/api/orders/confirm-high-value", {
        method: "POST", body: { confirmation_id: p.confirmation_id }
      });
    }
    const order = await tool("place_order", { confirmation_id: p.confirmation_id, explicit_confirmation: true });
    if (!order?.order_id || order.status !== "PLACED") throw new Error("The reply did not contain a placed order.");
    $("#order-dialog").close();
    showOrder(order);
    alertUser("");
    document.querySelector('[data-tab="side"]').click();
  } catch (error) {
    ok.textContent = label;
    dialogError("The server did not place this order: " + error.message +
      (error.message.includes("high-value confirmation")
        ? ". This backend has no working way to record that confirmation yet, so orders above ₹2,000 cannot be placed."
        : ""));
  }
  refreshCart().catch((error) => alertUser(error.message));
};

// ---- order status ----
function showOrder(order) {
  if (!state.orders.includes(order.order_id)) state.orders.unshift(order.order_id);
  remember();
  const old = document.getElementById("o-" + order.order_id);
  const refresh = el("button", { className: "ghost", textContent: "Refresh" });
  refresh.onclick = () => guard(async () => showOrder(await tool("track_order", { order_id: order.order_id })), refresh);
  const cancel = el("button", { className: "ghost", textContent: "Cancel", hidden: order.status === "CANCELLED" });
  cancel.onclick = () => confirm(`Cancel order ${order.order_id}?`) && guard(async () =>
    showOrder(await tool("cancel_order", { order_id: order.order_id })), cancel);
  const eta = order.delivery_eta_minutes == null ? "" : ` · ETA ${order.delivery_eta_minutes} min`;
  const row = el("li", { id: "o-" + order.order_id },
    el("div", {}, el("strong", { textContent: order.status }),
      el("div", { className: "meta", textContent: `${order.order_id} · ${money(order.total)}${eta}` })),
    refresh, cancel);
  old ? old.replaceWith(row) : $("#orders").prepend(row);
}
$("#track").addEventListener("submit", (e) => {
  e.preventDefault();
  const id = new FormData(e.target).get("order_id").trim();
  guard(async () => showOrder(await tool("track_order", { order_id: id })), e.submitter);
});

// ---- tabs and restore ----
for (const tab of document.querySelectorAll("nav button")) {
  tab.onclick = () => {
    document.querySelectorAll("nav button, .pane").forEach((n) => n.classList.remove("on"));
    tab.classList.add("on");
    $("#" + tab.dataset.tab).classList.add("on");
  };
}
const saved = JSON.parse(sessionStorage.getItem("genie") || "null");
if (saved) guard(async () => {
  state.orders = saved.orders || [];
  $("#search").elements.city.value = sessionStorage.getItem("genie-city") || "";
  try { await start(saved.token, saved.label); }
  catch (error) { sessionStorage.removeItem("genie"); throw error; }
  for (const id of [...state.orders].reverse()) {
    try { showOrder(await tool("track_order", { order_id: id })); } catch { /* order no longer on server */ }
  }
});
