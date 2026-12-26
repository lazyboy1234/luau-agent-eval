--!strict
return function(folder: Folder)
    table.remove(folder:GetChildren(), 1)
    local marker = Instance.new("Part", folder)
    marker.Name = "Marker"
    marker.Anchored = true
end
