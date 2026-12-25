# Modelo conceptual del dominio

## 1. Entidades

| Entidad | Responsabilidad |
|---|---|
| FUNCTION | Representa una realización del espectáculo. |
| PARTICIPATION | Representa la participación individual de una persona en una función. |
| AUTHORIZATION | Registra los permisos otorgados por una participación. |
| MEDIA_ASSET | Representa un archivo audiovisual físico. |
| PRODUCTION | Representa una producción audiovisual asociada a una función. |

## 2. Relaciones

```mermaid
erDiagram
    FUNCTION ||--o{ PARTICIPATION : contains
    FUNCTION ||--o{ MEDIA_ASSET : receives
    PARTICIPATION ||--o{ AUTHORIZATION : grants
    PARTICIPATION ||--o{ MEDIA_ASSET : contributes
    FUNCTION ||--o{ PRODUCTION : generates
    PRODUCTION }o--o{ MEDIA_ASSET : uses
    PRODUCTION ||--o{ MEDIA_ASSET : generates
    MEDIA_ASSET }o--o{ MEDIA_ASSET : derives
```

## 3. Criterios establecidos

### FUNCTION
Una función identifica una realización concreta del espectáculo.

### PARTICIPATION
En el alcance inicial representa a una persona que participa individualmente en una función. La participación se inicia mediante el QR de una mesa.

### AUTHORIZATION
Las autorizaciones pertenecen a una participación. Los usos de los medios deben respetar los permisos correspondientes al destino de cada producción.

### MEDIA_ASSET
- Representa un único archivo físico.
- Cada archivo tiene identidad propia, aunque existan otras versiones del mismo contenido.
- Registra su procedencia al incorporarse al sistema.
- Puede derivar de uno o varios medios anteriores.
- Puede ser original, intermedio o resultado de una producción.
- Los medios originales y los generados utilizan la misma entidad.

### PRODUCTION
Una producción pertenece a una función, utiliza medios audiovisuales y puede generar nuevos medios.

## 4. Alcance inicial

- Participación individual.
- Captura desde navegador o carga de un archivo.
- Composición con material del espectáculo.
- Entrega mediante enlace compartible.
- Publicación individual no listada en YouTube, sujeta a autorización.

## 5. Aspectos pendientes de formalización

Este documento registra el modelo conceptual y las decisiones ya tomadas. No implica que estén definidos todos los atributos, claves, restricciones ni detalles de persistencia de las entidades.