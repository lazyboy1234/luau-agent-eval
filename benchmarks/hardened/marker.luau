--!strict
return function(folder: Folder)
    local first = folder:GetChildren()[1]
    if first then first:Destroy() end
    local marker = Instance.new("Part")
    marker.Name = "Marker"
    marker.Anchored = true
    marker.Parent = folder
end
