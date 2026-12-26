--!strict
return function(store: DataStore, key: string, score: IntValue)
    return pcall(function()
        store:UpdateAsync(key, function(old)
            task.wait()
            return math.max(old or 0, score.Value)
        end)
    end)
end
