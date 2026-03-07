// TEMPLATE: Gemini Flash AI Wrapper
// Powers AI features inside factory-built apps (e.g. plant ID, receipt scanning)
// Super cheap and performant for on-device AI tasks

import Foundation

// MARK: - Gemini AI Service

actor GeminiAIService {
    static let shared = GeminiAIService()

    private let apiKey: String
    private let model: String
    private let baseURL = "https://generativelanguage.googleapis.com/v1beta"

    init(apiKey: String = "", model: String = "gemini-2.0-flash") {
        // API key injected at build time or from config
        self.apiKey = apiKey.isEmpty
            ? (Bundle.main.infoDictionary?["GEMINI_API_KEY"] as? String ?? "")
            : apiKey
        self.model = model
    }

    // MARK: - Text Generation

    func generateText(prompt: String, systemInstruction: String? = nil) async throws -> String {
        let url = URL(string: "\(baseURL)/models/\(model):generateContent?key=\(apiKey)")!

        var contents: [[String: Any]] = [
            ["role": "user", "parts": [["text": prompt]]]
        ]

        var body: [String: Any] = ["contents": contents]

        if let system = systemInstruction {
            body["systemInstruction"] = ["parts": [["text": system]]]
        }

        body["generationConfig"] = [
            "temperature": 0.7,
            "maxOutputTokens": 2048,
        ]

        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.httpBody = try JSONSerialization.data(withJSONObject: body)

        let (data, response) = try await URLSession.shared.data(for: request)

        guard let httpResponse = response as? HTTPURLResponse, httpResponse.statusCode == 200 else {
            throw GeminiError.requestFailed
        }

        let json = try JSONSerialization.jsonObject(with: data) as? [String: Any]
        guard let candidates = json?["candidates"] as? [[String: Any]],
              let content = candidates.first?["content"] as? [String: Any],
              let parts = content["parts"] as? [[String: Any]],
              let text = parts.first?["text"] as? String else {
            throw GeminiError.invalidResponse
        }

        return text
    }

    // MARK: - Image Analysis (Vision)

    func analyzeImage(_ imageData: Data, prompt: String) async throws -> String {
        let url = URL(string: "\(baseURL)/models/\(model):generateContent?key=\(apiKey)")!

        let base64Image = imageData.base64EncodedString()

        let contents: [[String: Any]] = [
            [
                "role": "user",
                "parts": [
                    ["text": prompt],
                    [
                        "inlineData": [
                            "mimeType": "image/jpeg",
                            "data": base64Image
                        ]
                    ]
                ]
            ]
        ]

        let body: [String: Any] = [
            "contents": contents,
            "generationConfig": [
                "temperature": 0.4,
                "maxOutputTokens": 2048,
            ]
        ]

        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.httpBody = try JSONSerialization.data(withJSONObject: body)

        let (data, response) = try await URLSession.shared.data(for: request)

        guard let httpResponse = response as? HTTPURLResponse, httpResponse.statusCode == 200 else {
            throw GeminiError.requestFailed
        }

        let json = try JSONSerialization.jsonObject(with: data) as? [String: Any]
        guard let candidates = json?["candidates"] as? [[String: Any]],
              let content = candidates.first?["content"] as? [String: Any],
              let parts = content["parts"] as? [[String: Any]],
              let text = parts.first?["text"] as? String else {
            throw GeminiError.invalidResponse
        }

        return text
    }
}

enum GeminiError: LocalizedError {
    case requestFailed
    case invalidResponse

    var errorDescription: String? {
        switch self {
        case .requestFailed: return "AI request failed. Please try again."
        case .invalidResponse: return "Unexpected AI response format."
        }
    }
}
