--!strict
local target = workspace:FindFirstChild("Target", true)
if not target or not target:IsA("BasePart") then return end
local marker = Instance.new("Part")
marker.Anchored = true
marker.CanCollide = false
marker.Position = target.Position + Vector3.new(0, 4, 0)
marker.Parent = workspace
local frame = game:GetService("RunService").Heartbeat:Connect(function()
    marker.Position = target.Position + Vector3.new(0, 4, 0)
end)
local function stop()
    frame:Disconnect()
    marker:Destroy()
end
target.Destroying:Once(stop)
script.Destroying:Once(stop)
