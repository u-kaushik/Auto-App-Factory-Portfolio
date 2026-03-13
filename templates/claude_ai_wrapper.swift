// TEMPLATE: Claude AI Wrapper
// Powers AI features inside factory-built apps using the Anthropic Messages API
// Supports text generation and image analysis (vision)

import Foundation

// MARK: - Claude AI Service

actor ClaudeAIService {
    static let shared = ClaudeAIService()

    private let apiKey: String
    private let model: String
    private let baseURL = "https://api.anthropic.com/v1/messages"

    init(apiKey: String = "", model: String = "claude-sonnet-4-6") {
        // API key read from Config.swift — developer must set before App Store submission
        self.apiKey = apiKey.isEmpty ? AppConfig.aiAPIKey : apiKey
        self.model = model
    }

    // MARK: - Text Generation

    func generateText(prompt: String, systemInstruction: String? = nil) async throws -> String {
        var request = URLRequest(url: URL(string: baseURL)!)
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.setValue(apiKey, forHTTPHeaderField: "x-api-key")
        request.setValue("2023-06-01", forHTTPHeaderField: "anthropic-version")

        var body: [String: Any] = [
            "model": model,
            "max_tokens": 2048,
            "messages": [["role": "user", "content": prompt]]
        ]

        if let system = systemInstruction {
            body["system"] = system
        }

        request.httpBody = try JSONSerialization.data(withJSONObject: body)

        let (data, response) = try await URLSession.shared.data(for: request)

        guard let httpResponse = response as? HTTPURLResponse, httpResponse.statusCode == 200 else {
            throw ClaudeError.requestFailed
        }

        let json = try JSONSerialization.jsonObject(with: data) as? [String: Any]
        guard let content = json?["content"] as? [[String: Any]],
              let text = content.first?["text"] as? String else {
            throw ClaudeError.invalidResponse
        }

        return text
    }

    // MARK: - Image Analysis (Vision)

    func analyzeImage(_ imageData: Data, prompt: String) async throws -> String {
        var request = URLRequest(url: URL(string: baseURL)!)
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.setValue(apiKey, forHTTPHeaderField: "x-api-key")
        request.setValue("2023-06-01", forHTTPHeaderField: "anthropic-version")

        let base64Image = imageData.base64EncodedString()

        let body: [String: Any] = [
            "model": model,
            "max_tokens": 2048,
            "messages": [[
                "role": "user",
                "content": [
                    [
                        "type": "image",
                        "source": [
                            "type": "base64",
                            "media_type": "image/jpeg",
                            "data": base64Image
                        ]
                    ],
                    ["type": "text", "text": prompt]
                ]
            ]]
        ]

        request.httpBody = try JSONSerialization.data(withJSONObject: body)

        let (data, response) = try await URLSession.shared.data(for: request)

        guard let httpResponse = response as? HTTPURLResponse, httpResponse.statusCode == 200 else {
            throw ClaudeError.requestFailed
        }

        let json = try JSONSerialization.jsonObject(with: data) as? [String: Any]
        guard let content = json?["content"] as? [[String: Any]],
              let text = content.first?["text"] as? String else {
            throw ClaudeError.invalidResponse
        }

        return text
    }
}

enum ClaudeError: LocalizedError {
    case requestFailed
    case invalidResponse

    var errorDescription: String? {
        switch self {
        case .requestFailed: return "AI request failed. Please try again."
        case .invalidResponse: return "Unexpected AI response format."
        }
    }
}
