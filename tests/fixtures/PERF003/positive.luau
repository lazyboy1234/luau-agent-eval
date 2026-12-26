--!strict
return game:GetService("RunService").RenderStepped:Connect(function()
    print(workspace:FindFirstChild("Goal", true))
end)
