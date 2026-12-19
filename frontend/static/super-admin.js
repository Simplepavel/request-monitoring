(() => {
    document.querySelectorAll("[data-confirm-admin-removal]").forEach((button) => {
        button.addEventListener("click", (event) => {
            if (!window.confirm("Снять с выбранного пользователя роль администратора?")) {
                event.preventDefault();
            }
        });
    });
})();
