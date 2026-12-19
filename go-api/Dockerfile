FROM golang:1.26-bookworm AS build
WORKDIR /src/go-api
COPY go.mod go.sum ./
RUN go mod download
COPY . .
RUN CGO_ENABLED=0 go build -trimpath -ldflags="-s -w" -o /out/go-api . \
    && CGO_ENABLED=0 go build -trimpath -ldflags="-s -w" -o /out/bootstrap-super-admin ./cmd/bootstrap-super-admin

FROM gcr.io/distroless/static-debian12:nonroot
COPY --from=build /out/go-api /usr/local/bin/go-api
COPY --from=build /out/bootstrap-super-admin /usr/local/bin/bootstrap-super-admin
EXPOSE 8080
ENTRYPOINT ["/usr/local/bin/go-api"]
