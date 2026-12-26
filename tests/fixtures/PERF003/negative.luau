--!strict
local goal = workspace:FindFirstChild("Goal", true)
return game:GetService("RunService").RenderStepped:Connect(function()
    print(goal)
end)
