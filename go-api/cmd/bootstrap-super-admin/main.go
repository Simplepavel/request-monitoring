package main

import (
	"context"
	"errors"
	"log"
	"os"
	"strings"
	"time"

	"github.com/jackc/pgx/v5"
	"github.com/jackc/pgx/v5/pgxpool"
	"github.com/joho/godotenv"
)

func main() {
	_ = godotenv.Load("../.env")
	databaseURL := strings.TrimSpace(os.Getenv("DATABASE_URL"))
	email := strings.TrimSpace(os.Getenv("SUPER_ADMIN_EMAIL"))
	if databaseURL == "" || email == "" {
		log.Fatal("Укажите DATABASE_URL и SUPER_ADMIN_EMAIL в окружении")
	}

	ctx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
	defer cancel()
	db, err := pgxpool.New(ctx, databaseURL)
	if err != nil {
		log.Fatal("Не удалось настроить подключение к БД: ", err)
	}
	defer db.Close()
	if err := db.Ping(ctx); err != nil {
		log.Fatal("Не удалось подключиться к БД: ", err)
	}

	tx, err := db.Begin(ctx)
	if err != nil {
		log.Fatal("Не удалось начать транзакцию: ", err)
	}
	defer tx.Rollback(ctx)

	var userID int64
	err = tx.QueryRow(ctx, `
		SELECT id FROM users WHERE lower(email) = lower($1) AND is_active FOR UPDATE
	`, email).Scan(&userID)
	if errors.Is(err, pgx.ErrNoRows) {
		log.Fatal("Активный пользователь не найден. Сначала зарегистрируйте его через приложение.")
	}
	if err != nil {
		log.Fatal("Не удалось найти пользователя: ", err)
	}

	var activeSuperAdminExists bool
	if err := tx.QueryRow(ctx, `
		SELECT EXISTS (
			SELECT 1 FROM super_admin_profiles WHERE is_active
		)
	`).Scan(&activeSuperAdminExists); err != nil {
		log.Fatal("Не удалось проверить существующих супер-администраторов: ", err)
	}
	if activeSuperAdminExists {
		log.Fatal("В БД уже есть активный супер-администратор; команда предназначена только для первичной настройки.")
	}

	if _, err := tx.Exec(ctx, `
		INSERT INTO user_roles (user_id, role_id)
		SELECT $1, id FROM roles WHERE name = 'super_admin'
		ON CONFLICT DO NOTHING
	`, userID); err != nil {
		log.Fatal("Не удалось назначить роль super_admin: ", err)
	}
	if _, err := tx.Exec(ctx, `
		INSERT INTO super_admin_profiles (user_id, is_active)
		VALUES ($1, TRUE)
		ON CONFLICT (user_id) DO UPDATE SET is_active = TRUE, deactivated_at = NULL
	`, userID); err != nil {
		log.Fatal("Не удалось создать профиль супер-администратора: ", err)
	}
	if err := tx.Commit(ctx); err != nil {
		log.Fatal("Не удалось сохранить начальную роль: ", err)
	}
	log.Printf("Пользователь %s (ID %d) назначен супер-администратором", email, userID)
}
