(() => {
    document.querySelectorAll("form[data-confirm-admin-removal]").forEach((form) => {
        form.addEventListener("submit", (event) => {
            const user = form.dataset.confirmAdminRemoval;
            if (!window.confirm(`Снять роль администратора у пользователя ${user}?`)) {
                event.preventDefault();
            }
        });
    });
})();
