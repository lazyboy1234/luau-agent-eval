--!strict
local frame = game:GetService("RunService").Heartbeat:Connect(function()
    local target = workspace:FindFirstChild("Target", true)
    if not target or not target:IsA("BasePart") then return end
    local marker = Instance.new("Part")
    marker.Position = target.Position + Vector3.new(0, 4, 0)
    marker.Parent = workspace
end)
script.Destroying:Once(function() frame:Disconnect() end)
