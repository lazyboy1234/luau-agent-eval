--!strict
return function(store: DataStore, key: string, score: IntValue)
    task.wait()
    local current = score.Value
    return pcall(function()
        store:UpdateAsync(key, function(old)
            return math.max(old or 0, current)
        end)
    end)
end
