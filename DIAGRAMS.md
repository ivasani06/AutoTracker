# AutoTracker Pro: Technical Diagrams

This document contains all the technical diagrams for the **AutoTracker Pro** project. These diagrams are rendered using Mermaid syntax.

## 1. System Architecture
This diagram shows the high-level architecture of the application, including the MVC pattern and external API integrations.

```mermaid
graph TD
    UI[Frontend: HTML5/CSS3/BS5/JS] <-> FC[Flask Controller]
    FC <-> SA[SQLAlchemy ORM]
    SA <-> DB[(SQLite DB)]
    FC <-> OA[OpenAI API]
    FC <-> TA[Twitter API]
    FC <-> TW[Twilio WhatsApp]
    FC <-> FR[FPDF Reporting]
    
    subgraph "External Ecosystem"
        OA
        TA
        TW
    end
```

## 2. Data Flow Diagram (DFD) - Level 0
The DFD illustrates the flow of information between the system and external entities.

```mermaid
graph LR
    User((Business Owner)) -- "Config & Posts" --> AT[AutoTracker Pro]
    Customer((Customer)) -- "Chat Inquiry" --> AT
    AT -- "Notifications" --> Customer
    AT -- "Analytics" --> User
    AT -- "Post Request" --> SM((Social Media API))
    AT -- "Context Query" --> AI((OpenAI API))
    AI -- "AI Reply" --> AT
```

## 3. Use Case Diagram
Defining the interactions between users and the system's core features.

```mermaid
graph TD
    subgraph "AutoTracker Pro Platform"
        UC1(Manage CRM)
        UC2(Track Subscriptions)
        UC3(Schedule Social Posts)
        UC4(Automate Payments)
        UC5(Generate Reports)
        UC6(Send Support Chat)
        UC7(View Portal)
    end
    
    BO[Business Owner] --> UC1
    BO --> UC2
    BO --> UC3
    BO --> UC4
    BO --> UC5
    
    C[Customer] --> UC6
    C --> UC7
```

## 4. Class Diagram
Representing the internal database models and their relationships.

```mermaid
classDiagram
    class User{
        +int id
        +string username
        +string password_hash
    }
    class Customer{
        +int id
        +string name
        +string email
        +string status
    }
    class Subscription{
        +int id
        +string name
        +float cost
        +datetime next_renewal
        +bool auto_pay
    }
    class Bill{
        +int id
        +float amount
        +datetime due_date
        +string status
    }
    class SocialPost{
        +int id
        +string platform
        +string content
        +datetime scheduled_time
    }
    class BankAccount{
        +int id
        +string bank_name
        +float balance
    }

    User "1" --> "*" Customer : manages
    User "1" --> "*" SocialPost : schedules
    User "1" --> "*" BankAccount : owns
    Customer "1" --> "*" Subscription : has
    Customer "1" --> "*" Bill : receives
    Subscription ..> BankAccount : linked for auto-pay
    Bill ..> BankAccount : linked for payment
```

## 5. Activity Diagram: Automated Billing Workflow
The logic used by the system to handle recurring payments.

```mermaid
graph TD
    A[Start: Daily Check] --> B{Bill/Sub Due?}
    B -- No --> Z[End]
    B -- Yes --> C{Auto-Pay Enabled?}
    C -- No --> E[Send Renewal Notification]
    C -- Yes --> D{Check Bank Balance}
    D -- Sufficient --> F[Deduct Amount]
    D -- Insufficient --> G[Send Balance Alert]
    F --> H[Update Status to 'Paid']
    H --> I[Log Transaction]
    I --> Z
    E --> Z
    G --> Z
```

## 6. Entity Relationship (ER) Diagram
Detailed database schema and cardinality.

```mermaid
erDiagram
    USER ||--o{ SOCIAL_CONNECTION : "has"
    USER ||--o{ USER_SETTINGS : "configures"
    USER ||--o{ BANK_ACCOUNT : "owns"
    USER ||--o{ CUSTOMER : "manages"
    USER ||--o{ SOCIAL_POST : "schedules"
    
    CUSTOMER ||--o{ SUBSCRIPTION : "subscribed_to"
    CUSTOMER ||--o{ BILL : "receives"
    CUSTOMER ||--o{ CHAT_MESSAGE : "sends_receives"
    
    SUBSCRIPTION }o--|| BANK_ACCOUNT : "paid_via"
    BILL }o--|| BANK_ACCOUNT : "paid_via"

    USER {
        int id PK
        string username
        string password_hash
    }

    SOCIAL_CONNECTION {
        int id PK
        int user_id FK
        string platform
        boolean is_connected
        string api_key
        string api_secret
        string access_token
        string access_token_secret
    }

    USER_SETTINGS {
        int id PK
        int user_id FK
        string openai_api_key
    }

    BANK_ACCOUNT {
        int id PK
        int user_id FK
        string account_name
        string bank_name
        string platform
        string account_number
        float balance
        boolean is_active
        datetime last_synced
        datetime created_at
    }

    CUSTOMER {
        int id PK
        int user_id FK
        string name
        string email
        string phone
        string whatsapp_number
        string status
        string address
        datetime created_at
    }

    SUBSCRIPTION {
        int id PK
        string name
        float cost
        string billing_cycle
        datetime next_renewal
        string status
        int customer_id FK
        boolean auto_pay
        int bank_account_id FK
    }

    BILL {
        int id PK
        float amount
        datetime due_date
        string status
        string category
        int customer_id FK
        boolean auto_pay
        int bank_account_id FK
    }

    CHAT_MESSAGE {
        int id PK
        int customer_id FK
        string message
        string sender
        datetime timestamp
    }

    SOCIAL_POST {
        int id PK
        int user_id FK
        string platform
        string content
        datetime scheduled_time
        string status
    }
```

## 7. Sequence Diagram: AI-Powered Reply
Detailed flow of the AI chatbot interaction.

```mermaid
sequenceDiagram
    participant C as Customer
    participant F as Flask Controller
    participant DB as SQLite Database
    participant AI as OpenAI API
    
    C->>F: Sends support query
    F->>DB: Fetch Customer context/history
    DB-->>F: Returns context
    F->>AI: Sends query + context
    AI-->>F: Returns intelligent reply
    F->>DB: Save ChatMessage
    F-->>C: Returns AI response to UI
```
