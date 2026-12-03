/*
    checkout.js
    The Vault Campus Marketplace
    CSC 405 Sp 26'
    Updated by Day Ekoi - 4/22/26
    - Reads cart from session via /auth/cart/json
    - Displays items with size, qty, and subtotals
    - Submits buyer details to /api/checkout/complete
    - Redirects to order confirmation on success
    Updated 10/27/26 - card details are collected by a Stripe-hosted field and turned
    into a payment token (pm_...) in the browser; only the token is sent to our server
    Updated 11/14/26 - 3-D Secure: if the server answers requires_action, Stripe.js shows the
    bank's verification pop-up (stripe.handleNextAction), then the order is completed by sending
    the verified payment intent id (pi_...) back to the server
*/

document.addEventListener("DOMContentLoaded", async () => {
    const itemsList = document.getElementById("checkoutItemsList");
    const totalDisplay = document.querySelector(".total-amount");
    const submitBtn = document.getElementById("submitCheckoutBtn");
    const errorMsg = document.getElementById("checkoutError");

    function showError(msg) {
        if (!errorMsg) return;
        errorMsg.textContent = msg;
        errorMsg.style.display = "block";
        errorMsg.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }

    function hideError() {
        if (errorMsg) errorMsg.style.display = "none";
    }

    // Load cart from Flask session
    let cart = [];
    try {
        const res = await fetch("/auth/cart/json");
        if (res.ok) cart = await res.json();
    } catch (e) {
        console.error("Failed to load cart:", e);
    }

    if (!Array.isArray(cart) || cart.length === 0) {
        if (itemsList) itemsList.innerHTML = '<p class="helper-text">Your bag is currently empty.</p>';
        if (totalDisplay) totalDisplay.textContent = "$0.00";
        if (submitBtn) {
            submitBtn.disabled = true;
            submitBtn.textContent = "Cart is Empty";
        }
        return;
    }

    // Render cart items in order summary
    let total = 0;
    if (itemsList) {
        itemsList.innerHTML = "";
        cart.forEach((item) => {
            const price = parseFloat(item.price || 0);
            const qty = parseInt(item.quantity || 1, 10);
            const subtotal = price * qty;
            total += subtotal;

            const row = document.createElement("div");
            row.style.cssText = "display:flex; justify-content:space-between; margin-bottom:10px; border-bottom:1px solid rgba(184,134,11,0.2); padding-bottom:8px;";
            //editd by rochele- xss fixes
            const details = document.createElement("div");

            const name = document.createElement("div");
            name.style.cssText = "font-weight:bold; color:#f0f0f0;";
            name.textContent = item.name || "Item";

            const info = document.createElement("div");
            info.style.cssText = "color:#888; font-size:0.82rem; margin-top:2px;";
            info.textContent = `${item.size ? `Size: ${item.size} | ` : ""}Qty: ${qty}`;

            details.appendChild(name);
            details.appendChild(info);

            const priceDisplay = document.createElement("span");
            priceDisplay.className = "gold";
            priceDisplay.style.cssText = "white-space:nowrap; align-self:center;";
            priceDisplay.textContent = `$${subtotal.toFixed(2)}`;

            row.appendChild(details);
            row.appendChild(priceDisplay);

            itemsList.appendChild(row);
        });
    }

    if (totalDisplay) totalDisplay.textContent = `$${total.toFixed(2)}`;

    // Stripe card field. Whatever the buyer types here goes directly to Stripe; this page
    // never reads the card number or CVC. Stripe gives back a PaymentMethod token instead.
    const publishableKey = document.querySelector('meta[name="stripe-publishable-key"]')?.content || "";
    const cardErrors = document.getElementById("cardErrors");
    let stripe = null;
    let cardElement = null;

    if (publishableKey && window.Stripe) {
        stripe = window.Stripe(publishableKey);
        cardElement = stripe.elements().create("card", {
            hidePostalCode: true,
            style: {
                base: {
                    color: "#ffffff",
                    fontFamily: "Arial, Helvetica, sans-serif",
                    fontSize: "16px",
                    "::placeholder": { color: "#888888" },
                },
                invalid: { color: "#ff6b6b", iconColor: "#ff6b6b" },
            },
        });
        cardElement.mount("#cardElement");
        cardElement.on("change", (event) => {
            if (cardErrors) cardErrors.textContent = event.error ? event.error.message : "";
        });
    } else {
        // No key configured, or Stripe.js was blocked from loading.
        showError("Online payments aren't available right now. Please try again later.");
        if (submitBtn) submitBtn.disabled = true;
    }

    // Sends the buyer details plus either the new card token (payment_method_id) or, after
    // bank verification, the verified payment (payment_intent_id). Throws on any error response.
    async function submitCheckout(payload) {
        const res = await fetch("/api/checkout/complete", {
            method: "POST",
            headers: {
                "Content-Type": "application/json",
                // CSRF protection added by Rochele Solmon
                "X-CSRFToken": document.querySelector('meta[name="csrf-token"]')?.content
                    || document.querySelector('input[name="csrf_token"]')?.value
            },
            body: JSON.stringify(payload),
        });

        const data = await res.json();
        if (!res.ok) {
            throw new Error(data.error || "Transaction failed.");
        }
        return data;
    }

    // Handle form submission
    const form = document.getElementById("checkoutForm");
    if (!form) return;

    form.addEventListener("submit", async (e) => {
        e.preventDefault();
        hideError();

        const firstName = (document.getElementById("firstName")?.value || "").trim();
        const lastName = (document.getElementById("lastName")?.value || "").trim();
        const email = (document.getElementById("buyerEmail")?.value || "").trim();
        const contact = (document.getElementById("contactNumber")?.value || "").trim();
        const meetingLocation = (document.getElementById("meetingLocation")?.value || "").trim();

        const cardholderName = (document.getElementById("cardholderName")?.value || "").trim();

        if (!firstName || !lastName || !email || !contact || !meetingLocation) {
            showError("All fields are required to complete your transaction.");
            return;
        }

        if (!cardholderName) {
            showError("Cardholder name is required to complete your transaction.");
            return;
        }

        if (!stripe || !cardElement) {
            showError("Online payments aren't available right now. Please try again later.");
            return;
        }

        if (submitBtn) {
            submitBtn.disabled = true;
            submitBtn.textContent = "Processing...";
        }

        try {
            // Hand the card field to Stripe and get back a token. A fresh token is made on every
            // attempt, so a declined card can simply be corrected and resubmitted.
            const { paymentMethod, error } = await stripe.createPaymentMethod({
                type: "card",
                card: cardElement,
                billing_details: { name: cardholderName, email },
            });
            if (error) {
                throw new Error(error.message || "Please check your card details.");
            }

            const buyer = {
                first_name: firstName,
                last_name: lastName,
                email,
                contact,
                meeting_location: meetingLocation,
                cardholder_name: cardholderName,
            };

            let data = await submitCheckout({ ...buyer, payment_method_id: paymentMethod.id });

            // 3-D Secure: the bank wants the buyer to verify. Stripe.js shows the bank's pop-up;
            // the card stays on hold (not charged) until the order is saved on the server.
            if (data.requires_action) {
                if (submitBtn) submitBtn.textContent = "Verifying with your bank...";
                const { error: verifyError } = await stripe.handleNextAction({
                    clientSecret: data.client_secret,
                });
                if (verifyError) {
                    throw new Error(verifyError.message
                        || "Your bank couldn't verify this card. Please try again or use a different card.");
                }
                if (submitBtn) submitBtn.textContent = "Processing...";
                data = await submitCheckout({ ...buyer, payment_intent_id: data.payment_intent_id });
            }

            window.location.href = `/order-confirmation?conf=${encodeURIComponent(data.confirmation_number)}`;
        } catch (err) {
            showError(err.message || "Something went wrong. Please try again.");
            if (submitBtn) {
                submitBtn.disabled = false;
                submitBtn.textContent = "Complete Transaction";
            }
        }
    });
});